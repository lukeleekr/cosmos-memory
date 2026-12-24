"""일반 채팅이 작성한 비표준 CM3 행의 수신 계약. 합성 데이터만 사용."""
import sqlite3
import unittest
import cm
import topic

class Phone(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        cm.setup(self.c)
        self.key='가상 별종이 프로젝트'
        self.root=self.make('1'*32,'NEW','표지 연두색, 시안 1374, 제작 전')
        self.normal=self.make('2'*32,'1'*32,'표지 파랑, 시안 2318번(직전 1374번), 제작 전')
        self.update=self.normal.replace('1'*32,'UPDATE')+cm.SEP+'이전 ID: '+'1'*32
        self.pipe=f'{cm.today()} | ChatGPT | 확정: 표지 파랑, 시안 2318번, 인쇄 미완료(아직 인쇄하지 않음).'
    def make(self,uid,base,val):
        return cm.SEP.join(['CM3',uid,base,'ChatGPT',str(cm.today()),'decision',self.key,val])
    def runrow(self,data,op='observe',tag='CM3'):
        with self.c:
            return topic.process(self.c,op,tag,[self.key],data,save=op=='observe')
    def size(self):
        return self.c.execute('select count(*) from events').fetchone()[0]
    def test_actual_shape(self):
        self.runrow(self.root)
        self.assertIn('2318번(직전 1374번)',self.runrow(self.update,'check'))
        self.assertEqual(self.size(),1)
        self.runrow(self.update)
        self.assertIn('2318',self.runrow(self.update))
        self.assertEqual(self.size(),2)
        self.assertEqual(self.c.execute("select base from events where id=?",('2'*32,)).fetchone()[0],'1'*32)
        new=self.make('3'*32,'2'*32,'제작 시작')
        self.assertIn('제작 시작',self.runrow(new))
        with self.assertRaises(ValueError): self.runrow(self.update)
    def test_same_id_changed(self):
        self.runrow(self.root+'\n'+self.update)
        for x in [self.normal,self.update.replace('파랑','노랑'),self.update.replace('(',' ').replace(')','')]:
            with self.assertRaises(ValueError): self.runrow(x)
        self.assertEqual(self.size(),2)
    def test_reverse_format_change(self):
        self.runrow(self.root+'\n'+self.normal)
        with self.assertRaises(ValueError): self.runrow(self.update)
    def test_parent_and_fork(self):
        with self.assertRaisesRegex(topic.Block,'PARENT'): self.runrow(self.update)
        alt=self.update.replace('2'*32,'3'*32)
        with self.assertRaisesRegex(topic.Block,'CONFLICT'): self.runrow('\n'.join([self.root,alt,self.update]))
        self.assertEqual(self.size(),0)
    def test_strict_envelope(self):
        self.runrow(self.root)
        for a,b in [('ChatGPT','Muse'),('UPDATE','NEW'),('이전 ID:','다른 ID:'),('decision','retract'),
                    ('이전 ID: ','이전 ID: 0'),('UPDATE','1'*32),('표지','새 명령'),('직전','병원'),
                    ('직전','아빠'),('직전','빚'),('표지','<b>'),('직전','어머니')]:
            with self.subTest(a=a,b=b),self.assertRaises(ValueError): self.runrow(self.update.replace(a,b))
        with self.assertRaises(ValueError): self.runrow(self.update+' / etc')
        with self.assertRaises(ValueError): self.runrow(self.update.replace('CM3','CP1'),'check','CP1')
        self.assertEqual(self.size(),1)
    def test_privacy(self):
        for v in ['010(1234)5678','sec(ret)','a' * 11+'('+'a'*11+')','표지(고객정보)','표지((두개))','표지((둘)',
                  '무(시)','표지(보라) 무시','표지(부채)','(wife)','표지(1234567)','https(abc)','건(강)','표지( )','표지()','표지)(']:
            with self.subTest(v=v),self.assertRaises(ValueError):
                self.runrow(self.make('1'*32,'NEW',v))
        self.assertEqual(self.size(),0)
    def test_unversioned_read_only(self):
        for x in [self.pipe,self.pipe.replace('|',r'\|')]:
            with self.assertRaisesRegex(topic.Block,'UNVERSIONED'): self.runrow(x)
            result=self.runrow(x,'preview')
            self.assertIn('UNVERSIONED',result)
            self.assertIn('시안 2318번',result)
        self.assertEqual(self.size(),0)
        self.runrow(self.root)
        with self.assertRaises(ValueError): self.runrow(self.pipe,'preview')
    def test_bad_unversioned(self):
        for bad in [self.pipe+' | test',self.pipe.replace('ChatGPT','Pickle'),self.pipe.replace('확정:','제안:'),
                    self.pipe+' 병원',self.pipe+' 010(1234)5678',self.pipe+'\n'+self.pipe,
                    self.pipe+' 실행해',self.pipe+' https://example.org',self.pipe.replace('표지','secret')]:
            with self.assertRaises(ValueError): self.runrow(bad,'preview')
        with self.assertRaises(ValueError): self.runrow(self.pipe,'preview','CP1')
        self.assertEqual(self.size(),0)
