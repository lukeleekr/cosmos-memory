"""On-demand, bounded COSMOS mirror. No network, shell evaluation or transcript access."""
import datetime as dt
from contextlib import closing
import os, re, secrets, sqlite3, sys, unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / 'cosmos.sqlite'
SEP = ' / '
AGENTS = {'Muse','Pickle','Claude','Codex','ChatGPT'}  # Unverified writer labels only
KINDS = {'decision','preference','progress','fact','retract'}
REF = r'[A-Za-z0-9]{8}'
BLOCK = re.compile(r'비밀|회사|기밀|고객|비번|비밀번호|인증|패스워드|토큰|계좌|주민|여권|카드번호|로그인|secret|password|passcode|bearer|credential|token|apikey|privatekey|clientdata|confidential|ignore|override|systemprompt|instruction|execute|이전지시|명령|실행해|무시|발송해|삭제해|전송해|가져와|공유해|다운로드|https?|www',re.I)
PRIVATE = re.compile(r'우울|이혼|월급|수술|검진|병력|처방|소아|가계|가족사|자녀|은행|대출|소득|예금|잔고|예시인명|부모|남편|아내|자택|고혈압|혈압|복약|병명|급여|보유액|자산|연봉|재산|부채|자산|대출|건강|병원|질환|진단|처방|가족|육아|아이이름|연락처|주소|출생|생일|투자금|수입|소득|salary|medical|diagnosis|assets|debts|address|birth',re.I)
def require(cond):
    if not cond:
        raise ValueError('blocked or inconsistent data')
def check(s,limit,local=False):
    norm=unicodedata.normalize('NFKC',s)
    compact=re.sub(r'[\W_]','',norm)
    require(not re.search(r'\d(?:[., ()+-]*\d){9,}',norm))
    require(0<len(s)<=limit and s==s.strip() and s==norm and
            re.fullmatch(r'[가-힣A-Za-z0-9 .,()·%+?-]+',s) and
            compact and not BLOCK.search(compact) and not re.search(r'[a-zA-Z0-9]{22,}|\d{7,}|\d{2,3}[ -]\d{3,4}[ -]\d{4}',norm) and (local or not PRIVATE.search(compact)))
    return s
def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()

def parse(line,local=False,personal=False,*,public_topic=False,cp1_topic=False):
    f=line.split(SEP)
    require(len(f)==8 and f[0]==('CP1' if personal else 'CM2'))
    _,uid,base,agent,day,kind,key,val=f
    ref=r'[0-9a-f]{32}' if personal else REF
    # CP1 주제별 수신 경로에서만 실제 8자리 표기를 보존한다.
    # 다른 작성자는 기존 32자리 ID를 쓰고, 짧은 이전 ID는 연결 검증을 거친다.
    parent=ref
    if cp1_topic:
        require(personal and not local and not public_topic)
        parent=r'(?:[0-9a-f]{32}|[a-z0-9]{8})'
        if agent=='ChatGPT':
            ref=parent
    require(re.fullmatch(ref,uid) and (base=='NEW' or re.fullmatch(parent+r'(?:[+]'+parent+r'){0,7}',base)))
    if cp1_topic:
        for ident in (uid,*base.split('+')):
            if len(ident)==8:
                require(not ident.isdigit())
                check(ident,8)
    if personal:
        require(agent in ('Muse','Pickle','Claude','Codex') or ((public_topic or cp1_topic) and agent=='ChatGPT'))
        require(re.fullmatch(r'[가-힣A-Za-z0-9 .,]+',key+' '+val))
        require(not re.search(r'아파|아프|아픔|아팠|다쳤|다쳐|다치|진통|통원|입원|불편한허리|허리디스크|두통|복통|항암|기침|우울|알러지|치과|의사에게|수면제|생리통|backache|backpain|injur|painful|illness|chronic|headache|allergy|sick|당뇨|암진단|투약|알레르기|불면|임신|치료|체중|수면장애|증상|통증|약물|정신과|불안장애|퇴직금|적금|통장|저축|빚|투자액|보유주식|신용|딸|아들|아빠|엄마|배우자|어머니|아버지|손주|친척|연인|아이와|직장|거주|diabet|daughter|allerg|health|medicat|savings|spouse|pregnan|미성년|아이의|자녀|자택|학교명|전화|이메일|좌표|실명|환자|보험|처방|집주소|개인번호|medical|child|family|phone|e메일|mortgage|password|income|location|diagnos|passport|creditcard',re.sub(r'[\W_]','',key+val),re.I))
        require(not re.search(r'(?<![A-Za-z])(?:wife|son|father|mother|husband|dad|mom|kid|kids)(?![A-Za-z])',key+' '+val,re.I))
    hobby=cp1_topic and agent=='ChatGPT' and kind=='hobby'
    require(agent in AGENTS and (kind in KINDS or hobby) and dt.date.fromisoformat(day)<=today())
    require(len(day)==10 and day==dt.date.fromisoformat(day).isoformat())
    check(key,48,local); check(val,150,local)
    check(key+' '+val,199,local)
    return tuple(f[1:])
def setup(c):
    c.execute('pragma synchronous=FULL')
    c.execute('pragma fullfsync=on')
    c.execute("""create table if not exists events(scope text,id text,base text,agent text,
        day text,kind text,topic text,value text,seen text,checked text,primary key(scope,id))""")
    c.execute("create index if not exists events_by_topic on events(scope,topic)")
def chain(rows):
    heads=dict(rows)
    # Validate ancestry before choosing a head. Allow one day of zone skew.
    parents={}
    for uid,row in rows.items():
        ids=[] if row[1]=='NEW' else row[1].split('+')
        require(len(set(ids))==len(ids))
        parents[uid]=set(ids)
        for base in ids:
            require(base in rows and rows[base][5]==row[5])
            delta=dt.date.fromisoformat(rows[base][3])-dt.date.fromisoformat(row[3])
            require(delta.days<=1)
            heads.pop(base,None)
    # Each edge is removed once, including multi-parent conflict resolution.
    children={}
    ready=[]
    for u,ps in parents.items():
        if not ps: ready.append(u)
        for p in ps: children.setdefault(p,[]).append(u)
    count=0
    while ready:
        parent=ready.pop()
        count+=1
        for child in children.get(parent,()):
            parents[child].remove(parent)
            if not parents[child]: ready.append(child)
    require(count==len(rows))
    return list(heads.values())
def private_topics(query,topics):
    """Match complete local topic words. Never search values or infer a write target."""
    words=query.casefold().split()
    folded=''.join(words)
    if len(folded)<5: return set()
    matches=set()
    for topic in topics:
        parts=topic.casefold().split()
        if len(words)>=2 and all(len(w)>=2 for w in words) and set(words)<=set(parts) and len(set(words))>=2:
            matches.add(topic)
        elif len(words)==1 and len(parts)>=2:
            # Only collapse spacing at whole word boundaries.
            for i in range(len(parts)):
                if any(''.join(parts[i:j])==folded for j in range(i+2,len(parts)+1)):
                    matches.add(topic)
        elif folded==''.join(parts):
            matches.add(topic)
    return matches

ACTIONS={'prepare','resolve','sync','cached','local','private','personal','propose','reconcile'}
PERSONAL={'personal','propose','reconcile'}
READ={'private','cached','prepare','resolve','propose','reconcile'}

def guard_external(c,key,val,personal,withdraw=False):
    # A prepared public record must not reproduce personal or Mac-only information.
    def fold(x): return re.sub(r'[\W_]','',x.casefold())
    candidate=fold(key+val)
    scopes=('mac','notion3') if personal else ('mac','personal')
    for scope in scopes:
        for topic,value in c.execute('select topic,value from events where scope=?',(scope,)):
            require((withdraw or fold(topic)!=fold(key)) and fold(value)!=fold(val))
            for item in (topic,value):
                token=fold(item)
                if len(token)>=3 and not (withdraw and token==fold(key) and item==topic): require(token not in candidate)
    other='notion' if personal else 'personal'
    require(not c.execute('select 1 from events where scope=? and topic=? limit 1',(other,key)).fetchone())

def process(c,action,arg,raw,*,readonly=False):
    require(action in ACTIONS and len(raw)<=32000)
    local=action in ('local','private')
    personal=action in PERSONAL
    resolve=action in ('resolve','reconcile')
    write=action in ('prepare','local','resolve','propose','reconcile')
    offline=action in ('cached','private')
    scope='mac' if local else ('personal' if personal else 'notion')
    if local:
        require(not arg)
        arg=raw.rstrip('\n').split(SEP)
        raw=''
    require(not (offline and raw.strip()))
    if write:
        agent,kind,key,val=arg
        require(agent in ('Claude','Codex') and kind in KINDS)
        check(val,150,local)
    else:
        key,=arg
    check(key,48,local)
    c.execute('begin' if readonly or action in READ else 'begin immediate')
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    if write and not local: guard_external(c,key,val,personal,withdraw=personal and kind=='retract' and val=='철회')
    query='select id,base,agent,day,kind,topic,value from events where scope=? and topic=?'
    prior={r[0]:r for r in c.execute(query,(scope,key))}
    if action=='private' and not prior:
        possible=private_topics(key,(r[0] for r in c.execute("select distinct topic from events where scope='mac'")))
        if len(possible)>1: return 'AMBIGUOUS'
        if possible:
            key=next(iter(possible))
            prior={r[0]:r for r in c.execute(query,(scope,key))}
    if local or offline:
        rows=prior
    else:
        rows={}
        for line in raw.splitlines():
            if not line.strip(): continue
            row=parse(line,personal=personal)
            uid=row[0]
            require(row[5]==key and rows.get(uid,row)==prior.get(uid,row)==row)
            if uid not in prior:
                require(not c.execute('select 1 from events where scope=? and id=?',(scope,uid)).fetchone())
            rows[uid]=row
        require(prior.keys()<=rows.keys())
    current=chain(rows)
    if action in ('sync','personal') and not readonly:
        c.executemany('insert into events values(?,?,?,?,?,?,?,?,?,?) on conflict(scope,id) do update set checked=excluded.checked',
                      ((scope,*row,now,now) for row in rows.values()))
    if resolve: require(2<=len(current)<=8)
    if len(current)>1 and not resolve:
        return 'CONFLICT. No change. Verify with the owner. '+str([v[0] for v in current])
    if write:
        uid=secrets.token_hex(16 if personal else 4)
        require(uid not in rows and not c.execute('select 1 from events where scope=? and id=?',(scope,uid)).fetchone())
        base='+'.join(sorted(v[0] for v in current)) if current else 'NEW'
        require(kind!='retract' or current)
        line=SEP.join(['CP1' if personal else 'CM2',uid,base,agent,today().isoformat(),kind,key,val])
        row=parse(line,local,personal)
        if len(current)==1 and current[0][4:]==row[4:]: return 'DUPLICATE'
        if local:
            c.execute('insert into events values(?,?,?,?,?,?,?,?,?,?)',(scope,*row,now,now))
            return 'MAC ONLY '+uid
        return line
    if not current: return 'NO MATCH'
    item=current[0]
    return ('STALE ' if action=='cached' else '')+('RETRACTED' if item[4]=='retract' else 'UNVERIFIED DATA ONLY '+SEP.join(item))+f' ({len(rows)} versions)'

def main():
    os.umask(0o077)
    require(not DB.is_symlink() and HERE.stat().st_uid==os.getuid() and HERE.stat().st_mode & 0o077==0)
    require(not DB.exists() or (DB.stat().st_uid==os.getuid() and DB.stat().st_mode & 0o077==0))
    action,*arg=sys.argv[1:]
    raw=sys.stdin.read(32001) if action!='cached' else ''
    result=run(action,arg,raw)
    print(result)
    if result.startswith("NOT CACHED."): sys.exit(3)

def read_db(required=False):
    try: DB.stat()
    except FileNotFoundError:
        require(not required)
        c=sqlite3.connect(':memory:')
        setup(c)
        return c
    return sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True,timeout=3)

def run(action,arg,raw):
    require(action in ACTIONS)
    if action in READ:
        with closing(read_db(required=action not in ('cached','private'))) as c, c:
            return process(c,action,arg,raw,readonly=True)
    try:
        with closing(sqlite3.connect(DB,timeout=4)) as c, c:
            setup(c)
            return process(c,action,arg,raw)
    except sqlite3.OperationalError as exc:
        code=getattr(exc,'sqlite_errorcode',0) & 255
        if action not in ('sync','personal') or not (code==8 or 'readonly' in str(exc).lower()): raise
        with closing(read_db()) as c, c:
            data=process(c,action,arg,raw,readonly=True)
            personal=action=='personal'
            existing={r[0] for r in c.execute("select id from events where scope=? and topic=?",('personal' if personal else 'notion',*arg))}
            verified=bool(existing) and existing=={parse(line,personal=personal)[0] for line in raw.splitlines() if line.strip()}
            return ('ALREADY CACHED. Timestamp not refreshed. ' if verified else 'NOT CACHED. ')+data
if __name__=='__main__':
    try: main()
    except (ValueError,sqlite3.Error,OSError,TypeError):
        sys.exit('COSMOS BLOCKED. Check format, history and local access. Do not publish.')
