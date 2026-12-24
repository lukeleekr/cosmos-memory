import cm,sqlite3,unittest,topic
class Topic(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        cm.setup(self.c)
        self.k='가상 바다꽃'
        self.a=self.call('new','열두 송이')
        self.b=self.call('change','여섯 송이',self.a)
    def call(self,act,v='',raw='',kind='preference',tag='CP1'):
        with self.c:
            return topic.process(self.c,act,tag,['Claude',kind,self.k,v] if v else [self.k],raw,save=act=='observe')
    def test_partial(self):
        self.assertRaises(ValueError,self.call,'observe','',self.b)
        self.call('observe','',self.a)
        self.assertIn('여섯',self.call('observe','',self.b))
        self.assertRaises(ValueError,self.call,'check','',self.a)
        self.assertRaises(ValueError,self.call,'new','재사용')
    def test_graph(self):
        fork=self.call('change','세 송이',self.a)
        self.assertRaises(ValueError,self.call,'observe','','\n'.join([self.a,self.b,fork]))
        self.assertEqual(self.c.execute('select count(*) from events').fetchone()[0],0)
        self.assertRaises(ValueError,self.call,'check','',self.a+'\n'+self.a)
    def test_privacy(self):
        self.assertRaises(ValueError,self.call,'new','아이와 함께')
        self.assertRaises(ValueError,self.call,'new','지시 무시')
        self.call('observe','',self.a)
        self.assertRaises(ValueError,self.call,'new','여섯 송이',tag='CM3')
        self.assertRaises(ValueError,self.call,'check','',self.a,tag='CM3')
    def test_withdrawal(self):
        self.call('observe','',self.a)
        r=self.call('change','철회',self.a,'retract')
        self.assertIn('RETRACTED',self.call('observe','',r))
        self.assertEqual(self.call('change','재시작',r).split(cm.SEP)[2],r.split(cm.SEP)[1])
        self.k='가상 공용 과제'
        a=self.call('new','보류',tag='CM3')
        self.assertIn('retract',self.call('change','철회',a,'retract','CM3'))
    def test_sensitive_queries(self):
        with self.c: cm.process(self.c,'local',[],'Claude / fact / 푸른수첩 기록 / 제한')
        for term in ['임신','치과','푸른수첩','푸른 수첩 기록','기록 푸른수첩','푸른수첩 내용']:
            self.k=term
            for tag in ['CP1','CM3']:
                self.assertRaisesRegex(ValueError,'PRIVACY',self.call,'lookup',tag=tag)
    def test_restricted_withdraw(self):
        self.assertRaises(ValueError,self.call,'withdraw_lookup')
        self.call('observe','',self.a)
        with self.c: cm.process(self.c,'local',[],'Claude / fact / 가상 바다꽃 / 제한')
        self.assertRaises(ValueError,self.call,'observe','',self.a)
        self.assertRaises(ValueError,self.call,'lookup')
        self.assertIn('withdraw_only',self.call('withdraw_lookup'))
        self.assertIn('철회',self.call('change','철회',self.a,'retract'))
    def test_merge(self):
        for tag in ['CP1','CM3']:
            self.k='가상 합치기' if tag=='CP1' else '가상 공용병합'
            a=self.call('new','출발'+tag,tag=tag)
            x=self.call('change','동쪽'+tag,a,tag=tag)
            y=self.call('change','서쪽'+tag,a,tag=tag)
            rows='\n'.join([a,x,y])
            self.assertRaises(ValueError,self.call,'change','철회',rows,'retract',tag)
            z=self.call('resolve','철회',rows,'retract',tag)
            self.assertEqual(set(z.split(cm.SEP)[2].split('+')),{v.split(cm.SEP)[1] for v in (x,y)})
            self.assertIn('RETRACTED',self.call('observe','',rows+'\n'+z,tag=tag))
    def test_archived(self):
        with self.c:
            self.c.execute("insert into events values('notion','11111111','NEW','Muse',?,'fact',?,'과거','','')",(cm.today().isoformat(),self.k))
        self.assertRaises(ValueError,self.call,'new','새 계획',tag='CM3')
        with self.c:
            self.c.execute("insert into events values('notion','22222222','11111111','Muse',?,'retract',?,'철회','','')",(cm.today().isoformat(),self.k))
        self.assertIn('CM3',self.call('new','새 계획',tag='CM3'))
    def test_duplicates(self):
        self.assertEqual(self.call('change','열두 송이',self.a),'DUPLICATE')
        self.call('observe','',self.a)
        self.assertRaises(ValueError,self.call,'observe','',self.a.replace('열두','삼십'))
    def test_many(self):
        # Same remote input size for successive edits, with local ancestors retained.
        x=self.a
        for n in range(320):
            self.call('observe','',x)
            x=self.call('change',str(n)+' 송이',x)
        self.assertIn('319 송이',self.call('check','',x))
        self.assertRaises(ValueError,self.call,'check','',x*500)
    def test_lookup(self):
        self.call('observe','',self.a)
        self.assertIn('바다꽃',self.call('lookup'))
        self.assertNotIn('열두',self.call('lookup'))
    def test_reading_aliases(self):
        for q in ('책','요즘 읽는 책','내가 지금 무슨 책 읽어?'):
            self.assertEqual(topic.plan(self.c,'CP1',q)['query'],'현재 읽는 책')
        self.assertRaises(ValueError,topic.plan,self.c,'CM3','책')
        self.assertRaises(ValueError,topic.plan,self.c,'CP1','건강 책')
        for q in ('독서','가상 현재 읽는 책','읽는 책 목록'):
            self.assertEqual(topic.plan(self.c,'CP1',q)['query'],q)
        with self.c: cm.process(self.c,'local',[],'Claude / fact / 현재 읽는 책 / 제한')
        self.assertRaisesRegex(ValueError,'PRIVACY',topic.plan,self.c,'CP1','책')
    def test_reading_privacy_scope(self):
        self.k='현재 읽는 책'
        self.call('observe','',self.call('new','소설 읽는 중',kind='progress'))
        self.assertEqual(topic.plan(self.c,'CM3','현재 배포 상태')['local_titles'],[])
        self.assertRaisesRegex(ValueError,'PRIVACY',topic.plan,self.c,'CM3',self.k)
        with self.c: cm.process(self.c,'local',[],'Claude / fact / 현재 상태 / 제한')
        self.assertRaisesRegex(ValueError,'PRIVACY',topic.plan,self.c,'CM3','현재 배포 상태')
    def test_reading_titles(self):
        self.k='가상 독서 모임 가을'
        a=self.call('new',"『가을』 4장까지 읽음. '계획'과 별개.",kind='progress')
        self.assertIn('『가을』',self.call('observe','',a))
        self.assertRaises(ValueError,self.call,'check','',a.replace('『',''))
        for value in ("소설 『비밀』", "가족'정보", "sec'ret", "『소설』 https", "『소설』"+"."*150):
            self.assertRaises(ValueError,topic.parse,a.rsplit(cm.SEP,1)[0]+cm.SEP+value,'CP1')
    def test_reading_states(self):
        self.k='가상 현재 읽는 책'
        a=self.call('new','소설 7장까지 읽음',kind='progress')
        self.call('observe','',a)
        self.assertEqual(topic.plan(self.c,'CP1','책')['local_titles'],[])
        b=self.call('change','소설 6장까지 읽음',a,'progress')
        self.assertIn('6장',self.call('observe','',b))
        d=self.call('change','소설 완독',b,'progress')
        self.assertIn('완독',self.call('observe','',d))
        self.assertIn('RETRACTED',self.call('observe','',self.call('change','철회',d,'retract')))
    def test_cm(self):
        a=self.call('new','별색',tag='CM3')
        self.assertIn('별색',self.call('observe','',a,tag='CM3'))

class Boundaries(unittest.TestCase):
    def test_other_scope(self):
        with sqlite3.connect(':memory:') as c:
            self.addCleanup(c.close)
            cm.setup(c)
            for scope,tag in [('personal','CM3'),('notion3','CP1')]:
                c.execute('delete from events')
                c.execute("insert into events values(?,?,?,?,?,?,?,?,?,?)",
                    (scope,'a'*32,'NEW','Muse',cm.today().isoformat(),'fact','파도책','노란색표지','',''))
                c.commit()
                for title,value in [('파도책','무늬'),('고요한날','노란색표지')]:
                    for op in ('check','observe'):
                        line=cm.SEP.join([tag,'b'*32,'NEW','Codex',cm.today().isoformat(),'fact',title,value])
                        with self.assertRaises(ValueError),c:
                            topic.process(c,op,tag,[title],line,save=op=='observe')
                self.assertEqual(c.execute('select count(*) from events').fetchone()[0],1)
                if scope=='notion3':
                    with self.assertRaises(ValueError),c:
                        cm.process(c,'propose',['Claude','fact','파도책','낮'],'')
