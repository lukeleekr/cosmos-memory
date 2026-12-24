"""인터넷이나 기존 DB를 쓰지 않고 CM3의 실제 검사 결과를 재현한다."""
import json
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'rollout'))
import cm
import topic

def simulate():
    name='가상 파도책'
    with closing(sqlite3.connect(':memory:')) as db:
        cm.setup(db)
        def command(op, raw='', who='Codex', body='', kind='decision'):
            with db:
                args=[who,kind,name,body] if body else [name]
                return topic.process(db,op,'CM3',args,raw,save=op=='observe')
        def web(uid, prev, text):
            return cm.SEP.join(['CM3',uid*32,prev,'ChatGPT',cm.today().isoformat(),'decision',name,text])
        def payload(row):
            return row.split(cm.SEP)[-1]
        def count():
            return db.execute("select count(*) from events").fetchone()[0]
        first=web('1','NEW','표지 남색, 시안 1204, 인쇄 전')
        second=web('2','1'*32,'표지 산호색, 시안 4507, 남색은 제목과 겹침, 인쇄 전')
        out=[]
        def log(op, result, state):
            if op!='fork':
                rows=db.execute("select id,base,agent,day,kind,topic,value from events where scope='notion3' and topic=?", (name,)).fetchall()
                head,=cm.chain({r[0]:r for r in rows})
                actual='철회, 조회 중단' if head[4]=='retract' else head[-1]
                if actual!=state:
                    raise AssertionError((op, actual))
                state=actual
            out.append(dict(event=op, result=result.split(' / ')[0].split(' DATA')[0], state=state, rows=count()))
        log('create',command('observe',first),payload(first))
        log('change',command('observe',second),payload(second))
        log('repeat',command('change',second,body=payload(second)),payload(second))
        log('read',command('check',second),payload(second))
        # Another app wrote from v1 before seeing v2. The local store must not pick a winner.
        sibling=command('change',second,who='Claude',body='표지 청록색, 시안 3010, 인쇄 전')
        sibling=sibling.replace('2'*32,'1'*32)
        both=second+'\n'+sibling
        try:
            command('observe',both)
        except topic.Block as exc:
            if str(exc)!='CONFLICT':
                raise
            log('fork','BLOCKED CONFLICT','최신 후보 2개, 선택 보류')
        else:
            raise AssertionError('fork accepted')
        # 합성 사용자 결정 이후에만 resolve를 호출한다.
        fixed=command('resolve',both,body='표지 산호색, 시안 4507, 두 제안 검토 후 확정, 인쇄 전')
        log('resolve',command('observe',both+'\n'+fixed),payload(fixed))
        end=command('change',fixed,body='철회',kind='retract')
        log('retract',command('observe',end),'철회, 조회 중단')
        expected=['CACHED UNVERIFIED','CACHED UNVERIFIED','DUPLICATE','CHECKED UNVERIFIED','BLOCKED CONFLICT','CACHED UNVERIFIED','CACHED RETRACTED']
        if [r['result'] for r in out]!=expected or [r['rows'] for r in out]!=[1,2,2,2,2,4,5]:
            raise AssertionError(out)
        return out

if __name__=='__main__':
    print(json.dumps(simulate(),indent=2,ensure_ascii=False))
