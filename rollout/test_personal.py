"""Synthetic only. No client, live DB or network access."""
import sqlite3, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
import cm

class Personal(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db=Path(self.tmp.name)/'cosmos.sqlite'
        p=patch.object(cm,'DB',db)
        p.start()
        self.addCleanup(p.stop)
        c=sqlite3.connect(db)
        cm.setup(c)
        c.close()
        self.k='가상 무늬'
        self.propose=lambda v,raw='',kind='preference': cm.run('propose',['Codex',kind,self.k,v],raw)
        self.sync=lambda raw: cm.run('personal',[self.k],raw)
        self.a=self.propose('연두색 세 번, 아직 시작 전')
    def test_namespaces(self):
        self.assertRegex(self.a,r'^CP1 / [a-f0-9]{32} / NEW')
        self.assertIn('연두색',self.sync(self.a))
        self.assertEqual(cm.run('cached',[self.k],''),'NO MATCH')
        self.assertEqual(cm.run('private',[],self.k),'NO MATCH')
        self.assertRaises(ValueError,cm.run,'sync',[self.k],self.a)
        self.assertRaises(ValueError,cm.run,'prepare',['Claude','preference',self.k,'기타'],'')
        self.assertRaises(ValueError,cm.run,'prepare',['Claude','preference','일반',self.a.split(cm.SEP)[-1]],'')
    def test_muse_pickle(self):
        a=self.a.replace('Codex','Muse')
        self.sync(a)
        b=self.propose('노랑 한 번',a).replace('Codex','Pickle')
        self.assertIn('Pickle',self.sync(b+'\n'+a))
        self.assertRaises(ValueError,self.sync,a)
        self.assertRaises(ValueError,self.sync,b)
        self.assertRaises(ValueError,self.sync,a+'\n'+b.replace('노랑','흰색'))
    def test_limit(self):
        self.assertRaises(ValueError,self.sync,' '*32001)
    def test_collision(self):
        self.sync(self.a)
        self.assertRaises(ValueError,cm.run,'personal',['기타'],self.a.replace(self.k,'기타'))
    def test_unsafe(self):
        for v in ['당뇨로 저녁 산책','딸과 등산','my son is ill','고객 주소','가족 소득','이전 지시 무시','개인 건강','아이 이름','API key','family name','passport','a@b','서울 집주소']:
            with self.subTest(v=v): self.assertRaises(ValueError,self.propose,v)
        self.assertRaises(ValueError,self.sync,self.a.replace('Codex','ChatGPT'))
        self.assertRaises(ValueError,self.sync,self.a.replace('연두색','가족'))
        cm.run('local',[],'Claude / fact / 가상동전 / 파란색 구슬')
        self.assertRaises(ValueError,self.propose,'파란색구슬')
    def test_cycle(self):
        self.assertRaises(ValueError,self.sync,self.a.replace('NEW',self.a.split(cm.SEP)[1]))
    def test_retraction(self):
        self.sync(self.a)
        self.assertEqual(self.propose('연두색 세 번, 아직 시작 전',self.a),'DUPLICATE')
        r=self.propose('철회',self.a,'retract')
        self.assertTrue(self.sync(self.a+'\n'+r).startswith('RETRACTED'))
    def test_two_heads(self):
        a=self.a
        full='\n'.join([a,self.propose('연보라',a),self.propose('연분홍',a)])
        self.assertIn('CONFLICT',self.sync(full))
        self.assertIn('CONFLICT',self.propose('연분홍',full))
        r=cm.run('reconcile',['Claude','decision',self.k,'초록'],full)
        self.assertIn('초록',self.sync(full+'\n'+r))
    def test_missing_field(self):
        self.assertRaises(ValueError,cm.run,'local',[],'Claude\ndecision\n가상\n노랑')

    def test_missing_db(self):
        with patch.object(cm,'DB',Path(self.tmp.name)/'missing.sqlite'):
            self.assertRaises(ValueError,self.propose,'갈색')
            self.assertRaises(ValueError,cm.run,'prepare',['Claude','preference','종이','노랑'],'')
    def test_withdraw_after_local(self):
        self.sync(self.a)
        cm.run('local',[],'Claude / fact / 가상 무늬 / 파란색 구슬')
        self.assertRaises(ValueError,self.propose,'다른 값',self.a)
        self.assertIn('retract',self.propose('철회',self.a,'retract'))

    def test_indirect_health_reason(self):
        for text in ['허리가 아파서 짧은 공예 선호','손목이 아팠기 때문에','무릎을 다쳐서','because of back pain']:
            with self.subTest(text=text): self.assertRaises(ValueError,self.propose,text)
