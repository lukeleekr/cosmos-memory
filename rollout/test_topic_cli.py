import pathlib,shutil,subprocess,sys,tempfile,unittest,sqlite3
from contextlib import closing
import cm,topic

class IsolatedTopic(unittest.TestCase):
    def test_absent_db(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ('topic.py','cm.py'):
                shutil.copy(pathlib.Path(__file__).parent/n,d)
            p=subprocess.run([sys.executable,'-B','topic.py','lookup','CP1','구름빛'],cwd=d,capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertEqual(p.stderr.strip(),'BLOCKED DB')
            self.assertFalse((pathlib.Path(d)/'cosmos.sqlite').exists())
    def test_resolution(self):
        for tag in topic.SOURCES:
            with closing(sqlite3.connect(':memory:')) as c:
                cm.setup(c)
                key='가상 물방울'
                def run(op,value=None,data=''):
                    with c:
                        return topic.process(c,op,tag,['Codex','decision',key,value] if value else [key],data,save=op=='observe')
                one=run('new','연두색')
                left=run('change','흰색',one)
                right=run('change','분홍색',one)
                old='\n'.join([one,left,right])
                combined=run('resolve','보라색',old)
                self.assertIn('보라색',run('observe',data=old+'\n'+combined))
                self.assertIn('withdraw_only',run('withdraw_lookup'))
                self.assertRaises(ValueError,run,'resolve','무효',combined)

    def test_isolated_success(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ('topic.py','cm.py'):
                shutil.copy(pathlib.Path(__file__).parent/n,d)
            path=pathlib.Path(d)/'cosmos.sqlite'
            with closing(sqlite3.connect(path)) as c:
                cm.setup(c)
            path.chmod(0o600)
            def invoke(*args,data=''):
                return subprocess.run([sys.executable,'-B','topic.py',*args],cwd=d,
                    capture_output=True,text=True,input=data,check=True).stdout
            name='가상 파도책'
            line=invoke('new','CM3','Codex','decision',name,'남색')
            self.assertIn('CACHED',invoke('observe','CM3',name,data=line))
            self.assertIn(name,invoke('lookup','CM3','파도책'))
            self.assertIn('남색',invoke('check','CM3',name,data=line))
