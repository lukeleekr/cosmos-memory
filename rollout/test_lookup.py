import unittest
import test_cm
class LocalLookup(unittest.TestCase):
    def setUp(self):
        harness=test_cm.Cases()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        self.step=harness.runstep
        self.step("local",[],"Codex / preference / 은빛마당 산책 표식 / 종이모자")
    def test_phrase_and_order(self):
        for q in ["은빛마당 산책","은빛마당산책","산책 은빛마당"]:
            self.assertIn("종이모자",self.step("private",[],q))
    def test_no_cross_scope(self):
        self.assertEqual("NO MATCH",self.step("cached",["은빛마당 산책"]))
    def test_ambiguous(self):
        self.step("local",[],"Claude / fact / 은빛마당 산책 장소 / 초록들판")
        self.assertEqual("AMBIGUOUS",self.step("private",[],"은빛마당 산책"))
        self.assertIn("종이모자",self.step("private",[],"은빛마당 산책 표식"))
    def test_avoid_general_queries(self):
        for q in ["산책","은빛","오늘","산책 표","은빛마당산책로"]:
            self.assertEqual("NO MATCH",self.step("private",[],q))
    def test_retract(self):
        self.step("local",[],"Codex / retract / 은빛마당 산책 표식 / 시험 중지")
        self.assertNotIn("종이모자",self.step("private",[],"은빛마당 산책"))
    def test_does_not_overwrite(self):
        self.step("local",[],"Claude / fact / 은빛마당 산책 / 다른 내용")
        self.assertIn("종이모자",self.step("private",[],"은빛마당 산책 표식"))
        self.assertIn("다른 내용",self.step("private",[],"은빛마당 산책"))
    def test_web_writer_is_metadata_only(self):
        a=self.step("prepare",["Codex","preference","도감","노랑"]).replace(" / Codex / "," / ChatGPT / ")
        self.assertIn("UNVERIFIED",self.step("sync",["도감"],a))
        with self.assertRaises(ValueError):
            self.step("local",[],"ChatGPT / fact / 도감 / 파랑")
        with self.assertRaises(ValueError):
            self.step("prepare",["ChatGPT","decision","도감","파랑"],a)
    def test_short_private_and_numbers(self):
        for value in ["내 종이모자를 가져감","은빛마당 산책 표식 언급","010.0000.0000"]:
            with self.assertRaises(ValueError):
                self.step("prepare",["Codex","decision","노트",value])
    def test_lock_failure(self):
        import sqlite3,cm
        from unittest.mock import patch
        with patch.object(cm.sqlite3,"connect",side_effect=sqlite3.OperationalError("database is locked")) as db:
            with self.assertRaises(sqlite3.OperationalError):
                cm.run("sync",["노트"],"")
            self.assertEqual(db.call_count,1)
    def test_disk_readonly(self):
        import subprocess,sys,shutil,os,tempfile
        from pathlib import Path
        import cm
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)
            target=d/"cm.py"
            shutil.copyfile(cm.__file__,target)
            def sync(rows):
                return subprocess.run([sys.executable,"-B",str(target),"sync","표지"],text=True,capture_output=True,input=rows)
            a=self.step("prepare",["Claude","decision","표지","노랑"])
            b=self.step("prepare",["Claude","decision","표지","갈색"],a)
            self.assertEqual(sync(a).returncode,0)
            db=d/"cosmos.sqlite"
            db.chmod(0o400)
            try:
                self.assertIn("ALREADY CACHED",sync(a).stdout)
                res=sync(a+"\n"+b)
                self.assertIn("NOT CACHED",res.stdout)
                self.assertEqual(res.returncode,3)
            finally: db.chmod(0o600)
    def test_readonly_existing(self):
        from unittest.mock import patch
        import cm,sqlite3
        a=self.step("prepare",["Claude","decision","도감","노랑"])
        self.step("sync",["도감"],a)
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            from pathlib import Path
            d=Path(t)/"d"
            c=sqlite3.connect(d)
            try:
                cm.setup(c)
                with c: cm.process(c,"sync",["도감"],a)
            finally: c.close()
            original=sqlite3.connect
            def limited(where,**kwargs):
                if where==d: raise sqlite3.OperationalError("readonly")
                return original(where,**kwargs)
            with patch.object(cm,"DB",d), patch.object(cm.sqlite3,"connect",limited):
                res=cm.run("sync",["도감"],a)
                self.assertIn("ALREADY CACHED",res)
                with self.assertRaises(ValueError):
                    cm.run("sync",["도감"],a.replace("노랑","다른 값"))
                b=self.step("prepare",["Claude","decision","도감","파랑"],a)
                res=cm.run("sync",["도감"],a+"\n"+b)
                self.assertIn("NOT CACHED",res)
                self.assertIn("노랑",cm.run("cached",["도감"],""))
                self.assertNotIn("파랑",cm.run("cached",["도감"],""))
                with self.assertRaises(sqlite3.OperationalError):
                    cm.run("local",[],"Claude / decision / 도감 / 파랑")
if __name__=='__main__': unittest.main()
