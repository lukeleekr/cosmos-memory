"""격리 모형. 입력을 섞고 전체 이력에서 최신 ID를 계산한다."""
import json, random, sqlite3, time, uuid, tempfile
from pathlib import Path

def reduce_heads(c):
    c.executescript("""
      drop table if exists heads;
      create table heads as
        select topic,uid,kind from events e where not exists(
          select 1 from events n where n.topic=e.topic and n.prev=e.uid);
      create unique index heads_key on heads(topic,uid);
    """)
    return set(c.execute('select topic,uid,kind from heads'))

def run(n):
    fixture=[]
    expected={}
    for i in range(n):
        t=0 if i%10==0 else (i-i//10-1)%10000+1
        u=uuid.uuid4().hex
        prev=expected.get(t,(None,None))[0]
        kind='retract' if prev and i%73==0 else 'decision'
        fixture.append((t,u,prev,kind))
        expected[t]=(u,kind)
    gold={(t,u,k) for t,(u,k) in expected.items()}
    random.Random(101).shuffle(fixture)
    with tempfile.TemporaryDirectory() as d:
        c=sqlite3.connect(Path(d)/'memory.sqlite')
        c.executescript("""create table events(topic integer,uid text primary key,prev text,kind text);
              create index successors on events(topic,prev);""")
        c.executemany('insert into events values(?,?,?,?)',fixture)
        c.commit()
        assert not c.execute("""select 1 from events e where prev is not null and not exists
             (select 1 from events p where p.uid=e.prev and p.topic=e.topic) limit 1""").fetchone()
        start=time.perf_counter()
        found=reduce_heads(c)
        ms=(time.perf_counter()-start)*1000
        assert found==gold
        with sqlite3.connect(Path(d)/'snapshot.sqlite') as snap:
            c.backup(snap)
        snap.close()
        # 동일 직전 ID에서 분기. 한 쪽만 도착하면 단독 결정으로 보인다.
        first=uuid.uuid4().hex
        second=uuid.uuid4().hex
        edits=[(0,first,expected[0][0],'decision'),(0,second,expected[0][0],'decision')]
        c.execute('insert into events values(?,?,?,?)',edits[0])
        c.commit()
        assert [r[1] for r in reduce_heads(c) if r[0]==0]==[first]
        c.execute('insert into events values(?,?,?,?)',edits[1])
        c.commit()
        branches=reduce_heads(c)
        assert {r[1] for r in branches if r[0]==0}=={first,second}
        c.close()
        snap=sqlite3.connect(Path(d)/'snapshot.sqlite')
        assert reduce_heads(snap)==gold
        snap.executemany('insert into events values(?,?,?,?)',edits[::-1])
        snap.commit()
        assert reduce_heads(snap)==branches
        snap.close()
    return dict(events=n,computed_heads=len(found),mismatches=len(gold^found),
          retracted=sum(k=='retract' for _,_,k in found),rebuild_ms=round(ms,2),
          backup_and_two_late_events_replayed=True,second_event_hidden_when_missing=True,branches_after_replay=2)
if __name__=='__main__':
    assert __debug__
    print(json.dumps([run(54750),run(109500)],indent=2))

