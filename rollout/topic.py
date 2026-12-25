"""현재 주제의 연결된 행만 확인한다. 네트워크 호출과 권한 변경은 하지 않는다."""
import datetime, hashlib, json, os, re, secrets, sqlite3, sys
from contextlib import closing
import cm

SOURCES={'CP1':'EXAMPLE-PERSONAL','CM3':'EXAMPLE-SHARED'}
SCOPES={'CP1':'personal','CM3':'notion3'}
LIMIT=32000
READING='현재 읽는 책'
VERIFIED_193='8a61c6f937b63c3a169ef35265309d6bbc5da771003266dcc9364c2e3424b191'
READING_QUERIES={'책','지금 읽는 책','요즘 읽는 책','읽는 책','무슨 책','무슨 책 읽어','지금 무슨 책 읽어','내가 지금 무슨 책 읽어'}
class Block(ValueError): pass

# 공용 업무 제목에서만 단독으로 겹칠 수 있는 일반어. 전체 제목 비교는 별도로 유지한다.
WORK_CONTEXT = frozenset({'작업','업무','에이전트','개발','배포','검수','빌드','테스트'})
WORK_TERMS = frozenset({'방식','방법','완료','진행','상태','기준','보고'})

def common_work_term(key, compact, name, matches):
    if len(matches) != 1:
        return False
    word = matches[0]
    words = key.split()
    return (word in WORK_TERMS and word in words and word in name.split()
            and compact.count(word) == 1 and not WORK_CONTEXT.isdisjoint(words))

def privacy(c,tag,key,*,receiving=False):
    try:
        parse(cm.SEP.join((tag,'0'*32,'NEW','Codex',cm.today().isoformat(),'fact',key,'검사')),tag)
    except ValueError:
        raise Block('PRIVACY') from None
    fold=lambda x:re.sub(r'[\W_]','',x.casefold())
    q=fold(key)
    scopes=('mac','personal') if tag=='CM3' else ('mac','notion3')
    for scope,name in c.execute('select distinct scope,topic from events where scope in (?,?)',scopes):
        tokens=[fold(t) for t in name.split() if len(fold(t))>=2 and t!='가상']
        # 내부 수신 검사에서만 CP1의 일반 분류어를 제외한다. 외부 검색과 Mac 전용 검사는 유지한다.
        if receiving and scope=='personal' and re.fullmatch(r'가상 [가-힣A-Za-z0-9]{2,20} 프로젝트',key):
            tokens=[t for t in tokens if t!='프로젝트']
        # 독서 상태의 공통 접두어만 제외한다. Mac 전용 주제는 그대로 검사한다.
        if scope=='personal' and name in (READING,'가상 '+READING):
            tokens=[t for t in tokens if t!='현재']
        target=fold(name)
        if q in target or target in q: raise Block('PRIVACY')
        matches=[t for t in tokens if t in q]
        if not matches: continue
        if tag=='CM3' and scope=='personal' and common_work_term(key,q,name,matches):
            continue
        raise Block('PRIVACY')

# 작성자 표기는 수신 데이터다. 로컬 작성 권한이나 명령으로 해석하지 않는다.
WIRE_TABLE={'CM3':'cm3_wire','CP1':'cp1_wire'}

def reading(parts):
    return (parts[0]=='CP1' and parts[5]=='progress' and
            (parts[6] in (READING,'가상 '+READING) or parts[6].startswith('가상 독서 모임 ')))

# ID가 없는 미리보기는 CM3 전용이다.
PIPE = re.compile(r'(\d{4}-\d{2}-\d{2}) (\\?\|) ChatGPT \2 (확정: .+)')
def phone_parts(parts):
    fields=list(parts)
    if len(fields)==9:
        ref=r'[0-9a-f]{32}|[a-z0-9]{8}' if fields[0]=='CP1' else r'[0-9a-f]{32}'
        parent=re.fullmatch(r'이전 ID: ('+ref+r')',fields.pop())
        cm.require(parent and fields[2]=='UPDATE')
        fields[2]=parent[1]
    cm.require(len(fields)==8 and fields[0] in SOURCES and fields[3]=='ChatGPT'
               and (fields[5] in ('fact','progress','preference','decision')
                    or (fields[0]=='CP1' and fields[5]=='hobby')))
    if fields[0]=='CP1':
        cm.require('+' not in fields[2])
    original=fields[7]
    marks="『』'" if reading(fields) else ''
    value=original.translate(str.maketrans(marks,'.'*len(marks)))
    cm.check(value,150)
    cm.check(fields[6]+' '+value,199)
    # 괄호로 쪼갠 금칙어·숫자열과 괄호 안 독립 단어를 모두 검사한다.
    cm.require(re.fullmatch(r'(?:[^()]|\([^()]*[^()\s][^()]*\))*',value))
    joined=original.translate(str.maketrans('','',marks+'()'))
    separated=' '.join(value.replace('(',' ').replace(')',' ').split())
    for variant in (joined,separated):
        row=cm.parse(cm.SEP.join(['CP1']+fields[1:7]+[variant]),personal=True,
                     public_topic=fields[0]=='CM3',cp1_topic=fields[0]=='CP1')
    return row[:-1]+(original,)

def preview(c,tag,key,raw):
    cm.require(tag=='CM3' and len(raw)<=LIMIT)
    match=PIPE.fullmatch(raw.removesuffix('\n'))
    cm.require(match and not c.execute(
        "select 1 from events where scope='notion3' and topic=?",(key,)).fetchone())
    privacy(c,tag,key,receiving=True)
    value=match[3]
    cm.require(len(value)<=150 and re.fullmatch(r'[가-힣A-Za-z0-9 .,():]+',value))
    clean=value.replace(':','.')
    # 형식 검사에만 임시 필드를 쓴다. ID나 버전을 발급·반환·저장하지 않는다.
    phone_parts(['CM3','0'*32,'NEW','ChatGPT',match[1],'decision',key,clean])
    phone_parts(['CM3','0'*32,'NEW','ChatGPT',match[1],'decision',key,value.replace(':','')])
    cm.guard_external(c,key,clean,False)
    return 'UNVERSIONED READ ONLY. NOT CACHED. '+match[1]+' / '+value

def wire(c,tag,uid,row,text,known):
    # 구형 8칸은 저장된 필드로 원문을 재구성한다. 다른 표기는 최초 수신 해시로 고정한다.
    canonical=cm.SEP.join((tag,*row))
    table=WIRE_TABLE[tag]
    exists=c.execute("select 1 from sqlite_master where type='table' and name=?",(table,)).fetchone()
    stored=c.execute(f'select digest from {table} where id=?',(uid,)).fetchone() if exists else None
    digest=hashlib.sha256(text.encode()).hexdigest()
    if stored:
        cm.require(known and stored[0]==digest)
    elif known:
        cm.require(text==canonical)
    return digest if text!=canonical else None

def parse(line,tag):
    if tag=='CM3' and PIPE.fullmatch(line):
        raise Block('UNVERSIONED')
    cm.require(tag in SOURCES and line.startswith(tag+cm.SEP))
    # 일반 Claude가 독서 진도에 사용하는 책제목 괄호와 인용부호만 검증용으로 바꾼다.
    # 원문을 보존해 같은 ID의 표기만 달라져도 변경을 탐지한다.
    parts=line.split(cm.SEP)
    # 이 공개 예제는 합성 댓글 ID 10자리를 쓴다. 대조한 과거 행 전체가 동일한
    # 경우에만 검사 사본에 구분자를 넣는다. 다른 숫자나 정정 행에는 적용하지 않는다.
    if tag=='CM3' and hashlib.sha256(line.encode()).hexdigest()==VERIFIED_193:
        checked=cm.parse('CP1'+line[3:].replace('12345 67890','12345 s67890'),personal=True)
        return checked[:-1]+(parts[7],)
    if tag=='CP1' and len(parts) in (8,9) and parts[3]=='ChatGPT':
        if parts[5]=='retract':
            cm.require(len(parts)==8 and parts[7]=='철회' and parts[2]!='NEW' and '+' not in parts[2])
            return cm.parse(line,personal=True,cp1_topic=True)
        return phone_parts(parts)
    if len(parts)==8 and reading(parts):
        value=parts[7]
        normalized=value.translate(str.maketrans("『』'",'...'))
        if value!=normalized:
            row=cm.parse(cm.SEP.join(parts[:7]+[normalized]),personal=True,cp1_topic=True)
            cm.parse(cm.SEP.join(parts[:7]+[value.translate(str.maketrans('', '', "『』'"))]),personal=True,cp1_topic=True)
            return row[:-1]+(value,)
    if tag=='CM3' and len(parts) in (8,9) and parts[3]=='ChatGPT' and (
            len(parts)==9 or '(' in parts[7] or ')' in parts[7]):
        return phone_parts(parts)
    # 웹 작성자 표기는 공개 가능한 주제의 출처에만 사용한다. 권한을 부여하지 않는다.
    return cm.parse('CP1'+line[3:],personal=True,public_topic=(tag=='CM3'),cp1_topic=(tag=='CP1'))

def plan(c,tag,query):
    # 주제명만 검색하고 내용·다른 영역은 조회하지 않는다.
    if tag=='CP1' and query.removesuffix('?') in READING_QUERIES:
        query=READING
    privacy(c,tag,query)
    cm.require(len(query)>=2)
    sql='select distinct topic from events where scope=? and instr(topic,?)>0 limit 6'
    if tag=='CP1' and query in (READING,'가상 '+READING):
        sql='select distinct topic from events where scope=? and topic=?'
    names=[r[0] for r in c.execute(sql,(SCOPES[tag],query))]
    return dict(data_source_url='collection://'+SOURCES[tag],query=query,max_highlight_length=0,
                local_titles=names,local_partial=len(names)>5)

def validate(c,tag,key,raw,resolve=False,wire_ids=None,*,withdraw_only=False):
    cm.require(tag in SOURCES and len(raw)<=LIMIT)
    cm.check(key,48)
    scope=SCOPES[tag]
    prior={r[0]:r for r in c.execute('select id,base,agent,day,kind,topic,value from events where scope=? and topic=?',(scope,key))}
    rows=dict(prior)
    supplied={}
    for text in raw.splitlines():
        if not text.strip(): continue
        r=parse(text,tag)
        uid=r[0]
        cm.require(r[5]==key and uid not in supplied and rows.get(uid,r)==r)
        if r[2]=='ChatGPT':
            digest=wire(c,tag,uid,r,text,uid in prior)
            if digest and wire_ids is not None:
                wire_ids[uid]=digest
            if r[4]=='retract':
                cm.require(r[-1]=='철회' and r[1]!='NEW')
            # 이미 같은 영역에 캐시한 제목의 철회문을 만드는 경우에만
            # 새 부모의 내용을 복제하거나 캐시하지 않고 ID를 참조한다.
            elif uid not in prior and not (withdraw_only and prior):
                privacy(c,tag,key,receiving=True)
                cm.guard_external(c,key,r[-1],tag=='CP1')
        if uid not in rows:
            cm.require(not c.execute('select 1 from events where scope=? and id=?',(scope,uid)).fetchone())
        supplied[uid]=r
        rows[uid]=r
    cm.require(bool(supplied) or not prior)
    missing={p for row in supplied.values() if row[1]!='NEW' for p in row[1].split('+') if p not in rows}
    if missing: raise Block('PARENT')
    heads=cm.chain(rows)
    if not (2<=len(heads)<=8 if resolve else len(heads)<=1) or any(h[0] not in supplied for h in heads): raise Block('CONFLICT')
    return rows,supplied,heads

def process(c,action,tag,args,raw,save=False):
    cm.require(action in ('lookup','withdraw_lookup','preview','check','observe','new','change','resolve') and tag in SOURCES)
    cm.require(not save or action=='observe')
    c.execute('begin immediate' if save else 'begin')
    if action=='preview':
        key,=args
        return preview(c,tag,key,raw)
    if action=='withdraw_lookup':
        key,=args
        cm.require(c.execute('select 1 from events where scope=? and topic=?',(SCOPES[tag],key)).fetchone())
        parse(cm.SEP.join((tag,'0'*32,'NEW','Codex',cm.today().isoformat(),'retract',key,'철회')),tag)
        return json.dumps(dict(data_source_url='collection://'+SOURCES[tag],query=key,max_highlight_length=0,withdraw_only=True),ensure_ascii=False)
    if action=='lookup':
        q,=args
        return json.dumps(plan(c,tag,q),ensure_ascii=False)
    write=action in ('new','change','resolve')
    if write:
        agent,kind,key,val=args
        cm.require(agent in ('Claude','Codex') and kind in cm.KINDS)
        cm.require((action=='new')==(not raw.strip()))
        cm.require(kind!='retract' or (action!='new' and val=='철회'))
    else: key,=args
    wire_ids={}
    withdrawing=action=='change' and kind=='retract'
    rows,supplied,heads=validate(c,tag,key,raw,action=='resolve',wire_ids,withdraw_only=withdrawing)
    if write:
        if len(heads)==1:
            old_kind,old_key,old_value=heads[0][4:]
            # 수신한 원문은 유지하고 취미 선호의 중복 비교만 표준 종류로 한다.
            if tag=='CP1' and old_kind=='hobby': old_kind='preference'
            if (old_kind,old_key,old_value)==(kind,key,val):return 'DUPLICATE'
        if kind!='retract':
            privacy(c,tag,key)
            cm.guard_external(c,key,val,tag=='CP1')
            if tag=='CM3':
                old={r[0]:r for r in c.execute("select id,base,agent,day,kind,topic,value from events where scope='notion' and topic=?",(key,))}
                if old:
                    past=cm.chain(old)
                    cm.require(len(past)==1 and past[0][4]=='retract')
        uid=secrets.token_hex(16)
        cm.require(uid not in rows and not c.execute('select 1 from events where scope=? and id=?',(SCOPES[tag],uid)).fetchone())
        base='+'.join(sorted(h[0] for h in heads)) or 'NEW'
        line=cm.SEP.join((tag,uid,base,agent,cm.today().isoformat(),kind,key,val))
        parse(line,tag)
        return line
    if not heads: return 'UNKNOWN'
    # 새로 받는 데이터도 검사한다. 이미 기억한 주제의 철회만 별도 처리한다.
    if heads[0][4]!='retract':
        privacy(c,tag,key,receiving=True)
    known={r[0] for r in c.execute('select id from events where scope=? and topic=?',(SCOPES[tag],key))}
    for row in supplied.values():
        if row[4]=='retract':
            cm.require(row[-1]=='철회' and row[1]!='NEW')
        elif row[0] not in known and row[2]!='ChatGPT':
            privacy(c,tag,key,receiving=True)
            cm.guard_external(c,key,row[-1],tag=='CP1')
    if save:
        if wire_ids:
            table=WIRE_TABLE[tag]
            c.execute(f'create table if not exists {table}(id text primary key,digest text not null)')
            c.executemany(f'insert into {table} values(?,?) on conflict(id) do nothing',wire_ids.items())
        now=datetime.datetime.now(datetime.timezone.utc).isoformat()
        c.executemany('insert into events values(?,?,?,?,?,?,?,?,?,?) on conflict(scope,id) do update set checked=excluded.checked',
                      ((SCOPES[tag],*row,now,now) for row in supplied.values()))
    head=heads[0]
    state='RETRACTED' if head[4]=='retract' else 'UNVERIFIED DATA ONLY '+cm.SEP.join(head)
    return ('CACHED ' if save else 'CHECKED ')+state

def main():
    os.umask(0o077)
    for p in (cm.HERE,cm.DB):
        cm.require(not p.is_symlink() and p.stat().st_uid==os.getuid() and not p.stat().st_mode&0o077)
    action,tag,*args=sys.argv[1:]
    raw='' if action in ('lookup','withdraw_lookup') else sys.stdin.read(LIMIT+1)
    save=action=='observe'
    with closing(sqlite3.connect(cm.DB.as_uri()+('?mode=rw' if save else '?mode=ro'),uri=True,timeout=4)) as c,c:
        print(process(c,action,tag,args,raw,save=save))
if __name__=='__main__':
    try: main()
    except Block as e: sys.exit('BLOCKED '+str(e))
    except (sqlite3.Error,OSError): sys.exit('BLOCKED DB')
    except (ValueError,TypeError): sys.exit('BLOCKED FORMAT OR PRIVACY')
