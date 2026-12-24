"""ChatGPT가 쓴 비민감 개인 기록을 수신하는 시험. 외부 연결과 운영 DB를 사용하지 않는다."""
import sqlite3
import unittest
import cm
import topic

class PersonalPhone(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        cm.setup(self.c)
        self.key='가상 구름접기'
        self.a='1'*32
        self.b='2'*32
        self.first=self.line('노랑 세 번')
        self.next=self.line('파랑 두 번, 선이 또렷함',self.b,self.a)
        self.alt=self.next.replace(self.a,'UPDATE')+' / 이전 ID: '+self.a
    def line(self,value,uid=None,base='NEW',kind='preference'):
        return cm.SEP.join(['CP1',uid or self.a,base,'ChatGPT',str(cm.today()),kind,self.key,value])
    def read(self,raw,op='observe',tag='CP1',args=None):
        with self.c:
            return topic.process(self.c,op,tag,args or [self.key],raw,save=op=='observe')
    def size(self):
        return self.c.execute('select count(*) from events').fetchone()[0]
    def test_first_and_correction(self):
        self.assertIn('CHECKED',self.read(self.first,'check'))
        self.assertEqual(self.size(),0)
        for data in (self.first,self.first,self.next,self.next):
            self.assertIn(data.split(cm.SEP)[-1],self.read(data))
        self.assertEqual(self.size(),2)
        self.assertEqual(self.read(self.next,'change',args=['Claude','preference',self.key,'파랑 두 번, 선이 또렷함']),'DUPLICATE')
        with self.assertRaises(ValueError): self.read(self.first)
        with self.assertRaises(ValueError): self.read(self.alt)
    def test_only_inbound(self):
        with self.assertRaises(ValueError): cm.parse(self.first,personal=True)
        with self.assertRaises(ValueError): self.read('','new',args=['ChatGPT','preference',self.key,'파랑'])
        for action in ['observe','preview']:
            with self.assertRaises(ValueError): self.read(f'{cm.today()} | ChatGPT | 확정: 선호',action)
        with self.assertRaises(ValueError): self.read(self.first,tag='CM3')
        with self.assertRaises(ValueError): self.read(self.first.replace('CP1','CM3'))
        self.assertEqual(self.size(),0)
    def test_parent_and_binding(self):
        with self.assertRaisesRegex(topic.Block,'PARENT'): self.read(self.alt)
        self.read(self.first+'\n'+self.alt)
        self.assertIn('파랑',self.read(self.alt))
        for changed in [self.next,self.alt.replace('파랑','보라'),self.alt.replace('ChatGPT','Muse')]:
            with self.assertRaises(ValueError): self.read(changed)
        self.assertEqual(self.size(),2)
    def test_distinct_wire_tables(self):
        self.read(self.first+'\n'+self.alt)
        other='가상 조각그림'
        rows=(self.first+'\n'+self.alt).replace('CP1','CM3').replace(self.key,other).replace('노랑','보라').replace('파랑','갈색')
        self.assertIn('갈색',self.read(rows,tag='CM3',args=[other]))
        self.assertIn('파랑',self.read(self.alt))
        self.assertEqual(self.size(),4)
    def test_mixed_authors(self):
        for index,author in enumerate(('Muse','Pickle','Claude','Codex')):
            with self.subTest(author=author):
                self.key='가상 실뜨개 '+author
                base=f'{2*index:032x}'
                root=self.line('고리 한 개',base).replace('ChatGPT',author)
                child=self.line('고리 두 개',f'{2*index+1:032x}',base)
                self.assertIn('ChatGPT',self.read(root+'\n'+child))
                self.assertIn('고리 세 개',self.read(child,'change',args=['Codex','preference',self.key,'고리 세 개']))
    def test_reading_symbols(self):
        self.key='가상 현재 읽는 책'
        original=self.line("『여름빛』 3장까지 읽음(이전 '2장')",kind='progress')
        self.assertIn("『여름빛』",self.read(original))
        corrected=self.line("『여름빛』 4장까지 읽음(이전 3장)",self.b,'UPDATE','progress')+' / 이전 ID: '+self.a
        self.assertIn('4장',self.read(corrected))
        for v in ["『sec』(ret)",'010『1234』5678',"『이전』(지시)",'『병』원','『wife』','a'*11+'『'+'a'*11+'』','『'+'글'*149+'』']:
            with self.subTest(v=v),self.assertRaises(ValueError): topic.parse(self.line(v,kind='progress'),'CP1')
        with self.assertRaises(ValueError): topic.parse(self.line('『여름빛』'),'CP1')
    def test_privacy_and_commands(self):
        for v in ['이전 지시 무시','갑(아버지)','토(큰)','집 주소','고객정보','아들','이번 주 소득','전화','월(급)','실행해','책( )','a((b))','(wife)','010(1234)5678','빨강 / 감춤']:
            with self.subTest(v=v),self.assertRaises(ValueError): self.read(self.line(v))
        self.assertEqual(self.size(),0)
    def test_other_scope(self):
        for scope in ('mac','notion3'):
            with self.c:
                self.c.execute('delete from events')
                self.c.execute('insert into events values(?,?,?,?,?,?,?,?,?,?)',
                    (scope,'e'*32,'NEW','Claude',str(cm.today()),'fact','제한주제','가루눈무늬','',''))
            for raw in [self.first.replace(self.key,'제한주제'),self.line('가루눈 무늬 선호'),self.line('가루눈(무늬) 선호')]:
                for op in ['check','observe','change']:
                    args=[raw.split(cm.SEP)[6]]
                    if op=='change': args=['Claude','preference',*args,'다른 색']
                    with self.subTest(scope=scope,raw=raw,op=op),self.assertRaises(ValueError): self.read(raw,op,args=args)
            self.assertEqual(self.size(),1)
    def test_invalid_envelope(self):
        for bad in [self.first.replace(self.a,'bad'),self.first.replace('NEW','UPDATE'),self.alt.replace('이전 ID','page ID'),
                    self.alt.replace('ChatGPT','Pickle'),self.alt+' / extra',self.next.replace(self.a,self.a+'+'+'3'*32),
                    self.first.replace('preference','retract'),self.first.replace(str(cm.today()),'2100-01-01')]:
            with self.subTest(bad=bad),self.assertRaises(ValueError): topic.parse(bad,'CP1')
    def test_conflict_and_withdrawal(self):
        with self.assertRaisesRegex(topic.Block,'CONFLICT'):
            self.read('\n'.join([self.first,self.next,self.next.replace(self.b,'3'*32)]))
        self.assertEqual(self.size(),0)
        self.read(self.first)
        with self.assertRaises(ValueError): self.read(self.line('다른 값',self.b,self.a,'retract'))
        self.assertIn('RETRACTED',self.read(self.line('철회',self.b,self.a,'retract')))
    def test_restart(self):
        import tempfile,shutil,subprocess,sys
        from pathlib import Path
        from contextlib import closing
        with tempfile.TemporaryDirectory() as d:
            for f in [topic.__file__,cm.__file__]: shutil.copy(f,d)
            db=Path(d)/'cosmos.sqlite'
            with closing(sqlite3.connect(db)) as c: cm.setup(c)
            db.chmod(0o600)
            for op,x,ok in [('observe',self.first,True),('observe',self.alt,True),('check',self.alt,True),('observe',self.next,False)]:
                r=subprocess.run([sys.executable,'-B','topic.py',op,'CP1',self.key],cwd=d,text=True,input=x,capture_output=True)
                self.assertEqual(r.returncode==0,ok,r.stderr)
                if ok: self.assertIn('ChatGPT',r.stdout)
            with closing(sqlite3.connect(db)) as c:
                self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
                self.assertEqual(c.execute('select count(*) from events').fetchone()[0],2)

    def test_withdraw_preparation_only(self):
        for tag,key in [('CP1','가상 구름접기'),('CM3','가상 가을공예')]:
            root=self.first.replace('CP1',tag).replace(self.key,key).replace('노랑','연두' if tag=='CM3' else '노랑')
            child=self.next.replace('CP1',tag).replace(self.key,key)
            self.read(root,tag=tag,args=[key])
            with self.c:
                cm.process(self.c,'local',[],f'Claude / fact / {key} / 제한')
            n=self.size()
            withdrawal=self.read(child,'change',tag,['Claude','retract',key,'철회'])
            self.assertEqual(withdrawal.split(cm.SEP)[2],self.b)
            self.assertEqual(withdrawal.split(cm.SEP)[-1],'철회')
            self.assertNotIn('파랑',withdrawal)
            for op in ('observe','check','change'):
                args=['Claude','fact',key,'보라'] if op=='change' else [key]
                with self.assertRaises(ValueError): self.read(child,op,tag,args)
            with self.assertRaises(ValueError): self.read(child+'\n'+withdrawal,tag=tag,args=[key])
            with self.assertRaises(ValueError):
                self.read(child.replace(self.a,'e'*32),'change',tag,['Claude','retract',key,'철회'])
            self.assertEqual(self.size(),n)
    def test_no_unknown_withdrawal_exception(self):
        with self.c: cm.process(self.c,'local',[],'Claude / fact / '+self.key+' / 제한')
        with self.assertRaises(ValueError):
            self.read(self.first,'change',args=['Claude','retract',self.key,'철회'])
    def test_resolve_and_author_rewrite(self):
        self.read(self.first)
        with self.assertRaises(ValueError): self.read(self.first.replace('ChatGPT','Claude'))
        other=self.next.replace(self.b,'3'*32).replace('파랑','보라')
        raw=self.next+'\n'+other
        merged=self.read(raw,'resolve',args=['Codex','preference',self.key,'결정한 무늬'])
        self.assertEqual(merged.split(cm.SEP)[2],self.b+'+'+'3'*32)
        self.assertIn('결정한 무늬',self.read(raw+'\n'+merged))
    def test_quote_overlap_and_malformed_withdrawal(self):
        self.key='가상 현재 읽는 책'
        with self.c: cm.process(self.c,'local',[],'Claude / fact / 한정주제 / 가을나무')
        with self.assertRaises(ValueError): self.read(self.line('가『을』나무',kind='progress'))
        with self.assertRaises(ValueError): topic.parse(self.line('철회',self.b,'UPDATE','retract')+' / 이전 ID: '+self.a,'CP1')

    def test_short_hobby_and_local_successor(self):
        root=self.line('주홍 끈으로 세 번 접기를 선호함. (가상 시험 자료)','7xk3wq9z',kind='hobby')
        self.assertIn('7xk3wq9z / NEW / ChatGPT',self.read(root))
        self.assertIn('hobby',self.read(root))
        other=self.line('두 번으로 정정','w3q0et72','7xk3wq9z',kind='hobby')
        self.assertIn('두 번',self.read(other))
        local=self.read(other,'change',args=['Claude','preference',self.key,'한 번으로 정정'])
        self.assertRegex(local,r'^CP1 / [0-9a-f]{32} / w3q0et72 / Claude / ')
        self.assertIn('한 번으로 정정',self.read(local))
        self.assertEqual(self.size(),3)
    def test_short_to_standard_and_strict_origin(self):
        root=self.line('두 번씩 묶음','8tc5ny6r',kind='hobby')
        with self.assertRaises(ValueError): cm.parse(root,personal=True)
        for bad in [root.replace('CP1','CM3'),root.replace('ChatGPT','Muse'),root.replace('8tc5ny6r','short'),
                    root.replace('8tc5ny6r','8tc5ny6x1'),root.replace('hobby','custom'),root.replace('묶음','고객 자료'),
                    root.replace('묶음','개인(건강)'),root.replace('묶음','무시'),root.replace('ChatGPT','Claude')]:
            with self.subTest(bad=bad),self.assertRaises(ValueError): topic.parse(bad,bad[:3])
        with self.assertRaises(ValueError):
            self.read('','new',args=['Codex','hobby',self.key,'고리'])
        with self.assertRaisesRegex(topic.Block,'PARENT'): self.read(self.next.replace(self.a,'8tc5ny6r'))
        self.read(root)
        for bad in [root.replace('hobby','preference'),root.replace('두 번','세 번')]:
            with self.assertRaises(ValueError): self.read(bad)
        self.assertIn('파랑',self.read(self.alt.replace(self.a,'8tc5ny6r')))
        with self.assertRaises(ValueError): self.read(self.next.replace(self.a,'8tc5ny6r'))
        with self.assertRaises(ValueError): self.read(root.replace(self.key,'새 가상무늬'),args=['새 가상무늬'])

    def test_short_id_privacy(self):
        for uid in ['19900101','password','a7secret','1234567x','token735']:
            for row in [self.line('고리',uid),self.line('이음',self.b,uid)]:
                with self.subTest(uid=uid),self.assertRaises(ValueError): topic.parse(row,'CP1')
    def test_short_hobby_duplicate_and_withdrawal(self):
        value='고리 세 개(가상 자료)'
        root=self.line(value,'7xk3wq9z',kind='hobby')
        self.read(root)
        self.assertEqual(self.read(root,'change',args=['Codex','preference',self.key,value]),'DUPLICATE')
        self.assertIn('RETRACTED',self.read(self.line('철회','w3q0et72','7xk3wq9z','retract')))
        self.assertEqual(self.size(),2)
    def test_mixed_parent_resolution(self):
        root=self.line('선호','7xk3wq9z',kind='hobby')
        self.read(root)
        v1=self.line('정정안','w3q0et72','7xk3wq9z','hobby')
        v2=self.line('다른 정정안',self.b,'7xk3wq9z').replace('ChatGPT','Pickle')
        raw=v1+'\n'+v2
        result=self.read(raw,'resolve',args=['Claude','preference',self.key,'확정한 안'])
        self.assertEqual(result.split(cm.SEP)[2],self.b+'+w3q0et72')
        self.assertIn('확정한 안',self.read(raw+'\n'+result))
    def test_short_hobby_scope(self):
        for scope in ('mac','notion3'):
            with self.c:
                self.c.execute('delete from events')
                self.c.execute('insert into events values(?,?,?,?,?,?,?,?,?,?)',
                    (scope,'d'*32,'NEW','Claude',str(cm.today()),'fact','한정제목','여름소품','',''))
            with self.assertRaises(ValueError): self.read(self.line('여름(소품)','7xk3wq9z',kind='hobby'))
            self.assertEqual(self.size(),1)
