"""확장성 검토 전용. 새 임시 DB와 합성값만 사용한다."""
import datetime as dt, hashlib, json, math, platform, sqlite3, statistics, tempfile, time
from pathlib import Path
import cm

def measure(f, n=101):
    f()
    times=[]
    for _ in range(n):
        start=time.perf_counter_ns()
        f()
        times.append((time.perf_counter_ns()-start)/1e6)
    return dict(n=n,median_ms=round(statistics.median(times),5),p95_ms=round(sorted(times)[math.ceil(.95*n)-1],5))

def bench(n,root):
    cm.DB=root/'trial.sqlite'
    c=sqlite3.connect(cm.DB)
    cm.setup(c)
    day=cm.today().isoformat()
    latest={}
    lines=[]
    hot=[]
    cold=[]
    batch=[]
    for i in range(n):
        topic=0 if i%10==0 else (i-i//10-1)%10000+1
        key=f'가상 모임 T{topic:05d}'
        base=latest.get(topic,'NEW')
        uid=f'{i+1:08x}'
        latest[topic]=uid
        v=f'순서 {i%97+1}번에 그림 한 장을 검토하기로 결정, 색 조합을 익히기 위해, 아직 시작 전'
        row=(uid,base,'Claude' if i%2 else 'Codex',day,'decision',key,v)
        line=cm.SEP.join(('CM2',*row))
        lines.append(line)
        if topic==0: hot.append(line)
        if topic==1: cold.append(line)
        batch.append(('notion',*row,day,day))
    c.executemany('insert into events values(?,?,?,?,?,?,?,?,?,?)',batch)
    c.commit()
    del batch
    full='\n'.join(lines)
    raw='\n'.join(hot)
    count=0
    size=0
    for line in hot:
        size+=len(line)+int(count>0)
        if size>32000: break
        count+=1
    coldkey='가상 모임 T00001'
    hotkey='가상 모임 T00000'
    result=dict(events=n,topics=len(latest),db_bytes=cm.DB.stat().st_size,full_chars=len(full),
        full_utf8=len(full.encode()),cold_events=len(cold),cold_chars=len('\n'.join(cold)),
        hot_events=len(hot),hot_chars=len(raw),hot_max_rows=count,latest_chars=len(hot[-1]),
        last_five_chars=len('\n'.join(hot[-5:])),estimated_tokens_if_0_4_to_1_per_char=[round(len(full)*.4),len(full)])
    def current():
        assert latest[1] in cm.run('cached',[coldkey],'')
    def sync():
        assert latest[1] in cm.run('sync',[coldkey],'\n'.join(cold))
    result['cached_cold']=measure(current,11)
    result['sync_cold']=measure(sync,11)
    try:
        cm.run('sync',[hotkey],raw)
        raise AssertionError('expected input limit')
    except ValueError:
        assert len(raw)>32000
        result['hot_sync']='blocked'
    def scan():
        assert [s for s in full.splitlines() if hotkey in s][-1]==hot[-1]
    result['text_scan']=measure(scan,11)
    c.executescript("""
        create index topic_history on events(scope,topic,day desc,id desc);
        create table heads(scope text, topic text, id text, primary key(scope,topic,id)) without rowid;
    """)
    c.executemany('insert into heads values(?,?,?)',[('notion',f'가상 모임 T{k:05d}',v) for k,v in latest.items()])
    c.commit()
    result['indexed_db_bytes']=cm.DB.stat().st_size
    sql="""select e.id,e.kind,e.value from heads h join events e on e.scope=h.scope and e.id=h.id
           where h.scope=? and h.topic=? limit 2"""
    def fetch(t):
        return c.execute(sql,('notion',t)).fetchall()
    for key,label in [(hotkey,'hot'),(coldkey,'cold')]:
        assert fetch(key)[0][0]==latest[int(key[-5:])]
        result['indexed_'+label]=measure(lambda:fetch(key),1001)
    result['indexed_plan']=[x[-1] for x in c.execute('explain query plan '+sql,('notion',hotkey))]
    # 무작위 ID나 날짜로 최신값을 판정하지 않는다. 직전 ID를 따라간다.
    def history():
        cur=fetch(hotkey)[0][0]
        for _ in range(5):
            cur=c.execute('select base,kind,value from events where scope=? and id=?',('notion',cur)).fetchone()[0]
    result['history5']=measure(history)
    mismatches=sum([row[0] for row in fetch(f'가상 모임 T{k:05d}')]!=[v] for k,v in latest.items())
    result['exact_key_mismatches']=mismatches
    assert not mismatches
    assert not fetch('가상 모임') and not fetch('가상모임 T00000')
    assert not c.execute(sql,('mac',hotkey)).fetchall()
    c.execute("insert into heads values('notion',?,?)",(hotkey,hot[-2].split(cm.SEP)[1]))
    assert len(fetch(hotkey))==2
    c.rollback()
    assert len(fetch(hotkey))==1
    result['synthetic_checks']=['exact_keys','two_head_detection_only','scope_filter','rollback','no_fuzzy_match']
    # 이력 검증 비용은 제한된 표본만 측정한다.
    result['chain']={}
    for nr in [50,100,200,400,800]:
        rows=[cm.parse(x) for x in hot[:nr]]
        byid={r[0]:r for r in rows}
        result['chain'][nr]=measure(lambda:cm.chain(byid),5)
    c.close()
    return result

if __name__=='__main__':
    assert __debug__
    data=dict(at=dt.datetime.now().astimezone().isoformat(),python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,platform=platform.machine(),code=hashlib.sha256(Path(cm.__file__).read_bytes()).hexdigest(),cases=[])
    for n in (54750,109500):
        with tempfile.TemporaryDirectory() as name:
            data['cases'].append(bench(n,Path(name)))
    print(json.dumps(data,ensure_ascii=False,indent=2))

