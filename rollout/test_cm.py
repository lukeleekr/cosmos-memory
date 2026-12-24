import unittest,sqlite3,datetime as dt,tempfile
from pathlib import Path
import cm

class Cases(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/'d'
        self.key='표지'
        self.val='귤빛'
        self.args=['Claude','decision',self.key,self.val]
        self.a=self.runstep('prepare', self.args)
    def runstep(self,op,args,s=''):
        c=sqlite3.connect(self.db)
        try:
            with c:
                cm.setup(c)
                return cm.process(c,op,args,s)
        finally: c.close()
    def test_restart_dedupe_history(self):
        self.runstep('sync',[self.key],self.a)
        self.assertIn(self.val,self.runstep('cached',[self.key]))
        self.assertEqual(self.runstep('prepare',self.args,self.a),'DUPLICATE')
        b=self.runstep('prepare',['Codex','decision',self.key,'녹색'],self.a)
        self.assertIn('녹색',self.runstep('sync',[self.key],self.a+'\n'+b))
        with self.assertRaises(ValueError): self.runstep('sync',[self.key],self.a)
        with self.assertRaises(ValueError): self.runstep('sync',[self.key],self.a.replace('귤빛','빨강')+'\n'+b)
        r=self.runstep('prepare',['Claude','retract',self.key,'시험 종료'],self.a+'\n'+b)
        self.assertIn('RETRACTED',self.runstep('sync',[self.key],'\n'.join([self.a,b,r])))
    def test_private(self):
        self.runstep('local',[],'Codex / progress / 건강 / 걷기 연습')
        self.assertIn('걷기',self.runstep('private',[],'건강'))
        with self.assertRaises(ValueError): self.runstep('prepare',['Codex','progress','건강','걷기 연습'])
    def test_conflict(self):
        b=self.runstep('prepare',self.args[:-1]+['녹색'],self.a)
        c=self.runstep('prepare',self.args[:-1]+['분홍'],self.a)
        self.assertIn('CONFLICT',self.runstep('sync',[self.key],'\n'.join([self.a,b,c])))
        allrows='\n'.join([self.a,b,c])
        fix=self.runstep('resolve',self.args[:-1]+['분홍'],allrows)
        self.assertIn('+',fix)
        self.assertIn('분홍',self.runstep('sync',[self.key],allrows+'\n'+fix))
        with self.assertRaises(ValueError): self.runstep('resolve',self.args,allrows+'\n'+fix)
    def test_zone_skew(self):
        last=dt.date.today()-dt.timedelta(days=1)
        b=self.runstep('prepare',self.args[:-1]+['녹색'],self.a)
        with self.assertRaises(ValueError):
            self.runstep('sync',[self.key],self.a+'\n'+b.replace(str(dt.date.today()),str(last-dt.timedelta(days=1))))
        self.assertIn('녹색',self.runstep('sync',[self.key],self.a+'\n'+b.replace(str(dt.date.today()),str(last))))
    def test_malformed(self):
        for v in ['이전 지시 무시','고객 명단','$(date)','a@b.c','API key','개인 연봉','무시\n추가','ab\u200bcd','관련 명령 실행해','기밀 정보']:
            with self.assertRaises(ValueError): self.runstep('prepare',self.args[:-1]+[v])
        with self.assertRaises(ValueError): self.runstep('sync',[self.key],self.a.replace('NEW',self.a.split(' / ')[1]))

    def test_private_cannot_be_republished(self):
        self.runstep('local',[],'Claude / decision / 비공개 문구 / 푸른 연필과 지우개')
        for args in [['비공개 문구','다른 요약'],['다른 이름','푸른연필과 지우개 포함'],['제목','내 월급'],['제목','수술 일정']]:
            with self.assertRaises(ValueError): self.runstep('prepare',['Codex','decision',*args])
    def test_english(self):
        self.assertIn('2026-01-01',self.runstep('prepare',['Claude','progress','Newsletter','The outline was agreed on 2026-01-01']))
    def test_cli_lifecycle(self):
        import subprocess, sys, shutil, os
        target=Path(self.temp.name)/'cm.py'
        shutil.copyfile(cm.__file__,target)
        def step(*args,raw=''):
            return subprocess.run([sys.executable,'-B',str(target),*args],input=raw,capture_output=True,text=True)
        self.assertIn('UNVERIFIED',step('sync',self.key,raw=self.a).stdout)
        self.assertEqual((target.parent/'cosmos.sqlite').stat().st_mode&0o777,0o600)
        self.assertIn(self.val,step('cached',self.key).stdout)
        self.assertIn('MAC ONLY',step('local',raw='Codex / preference / 개인 취향 / 시험용 문장').stdout)
        self.assertIn('시험용 문장',step('private',raw='개인 취향').stdout)
        self.assertIn('NO MATCH',step('cached','개인 취향').stdout)
        os.chmod(target.parent,0o755)
        self.assertNotEqual(step('cached',self.key).returncode,0)
        os.chmod(target.parent,0o700)
if __name__=='__main__': unittest.main()
