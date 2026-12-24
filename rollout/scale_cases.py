"""합성 시험. 접근 권한, 네트워크, 실제 앱 동작과 무관한 조회·복구 규칙 확인."""
from itertools import permutations
from collections import defaultdict
import json
import unicodedata

def normal(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())

def evaluate():
    exact={}
    aliases=defaultdict(set)
    tests=[]
    for i in range(10000):
        key=f'가상 연습 T{i:05d}'
        exact[key]=i
        for alias in (key,f'T{i:05d} 연습',f'모임 {i//2}'):
            aliases[normal(alias)].add(i)
        tests.extend([('exact',key,i),('spacing',key.replace(' ','  ').lower(),i),
                      ('alias',f'T{i:05d} 연습',i),('ambiguous',f'모임 {i//2}',None),
                      ('unknown',f'그때 정한 방법 {i}',i)])
    result={}
    for kind,q,true_id in tests:
        found=aliases.get(normal(q),set())
        choice=next(iter(found)) if len(found)==1 else None
        data=result.setdefault(kind,dict(total=0,exact_correct=0,alias_correct=0,alias_wrong=0,abstain=0))
        data['total']+=1
        data['exact_correct']+=true_id is not None and exact.get(q)==true_id
        data['alias_correct']+=true_id is not None and choice==true_id
        data['alias_wrong']+=choice is not None and choice!=true_id
        data['abstain']+=choice is None
    return result

def read(received,complete=True,denied=frozenset()):
    if not complete:return 'unknown'
    unique={}
    for event,parents,action in received:
        entry=(parents,action)
        if unique.setdefault(event,entry)!=entry:return 'unknown'
    if not unique:return 'unknown'
    if denied.intersection(unique):return 'suppressed'
    parents={p for ps,_ in unique.values() for p in ps}
    if not parents<=unique.keys():return 'unknown'
    known=set()
    while len(known)<len(unique):
        step={k for k,(ps,_) in unique.items() if k not in known and set(ps)<=known}
        if not step:return 'unknown'
        known.update(step)
    heads=set(unique)-parents
    if len(heads)!=1:return 'conflict'
    return unique[heads.pop()][1]

def replay():
    a=('A',(),'original')
    b=('B',('A',),'change')
    c=('C',('A',),'other')
    d=('D',('B','C'),'resolved')
    e=('E',('D',),'retracted')
    cases=[([a,b,b],'change'),([a,b,c],'conflict'),([a,b,c,d],'resolved'),([a,b,c,d,e],'retracted'),
           ([a,d],'unknown'),([a,b,('B',('A',),'different')],'unknown')]
    n=0
    for rows,expected in cases:
        for order in set(permutations(rows)):
            assert read(order)==expected
            n+=1
    assert read([a,b],complete=False)=='unknown'
    assert read([a,b],denied={'A'})=='suppressed'
    # 비교용 반례. 전송 누락을 모르면 충돌을 감지할 수 없다.
    return dict(order_tests=n,incomplete='unknown',restore_with_denylist='suppressed',
                if_missing_sibling_is_undetected=read([a,b]),if_all_arrive=read([a,b,c]),
                stale_restore_without_denylist=read([a,b]))
if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(lookup=evaluate(),model=replay()),indent=2))

