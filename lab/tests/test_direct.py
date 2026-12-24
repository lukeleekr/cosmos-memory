import unittest
import tempfile
from direct import Ledger, EXAMPLES

KEY = "sign.material"


class DirectTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.s = Ledger(t.name)
        self.addCleanup(self.s.m.close)

    def submit(self, sid, v="자작나무", rev=0, why="", origin="human", key=KEY):
        e = self.s.begin("claude", sid, origin)
        out = self.s.write(e, key, v, why, rev)
        self.s.end(e)
        return out

    def test_repeat_and_correct(self):
        self.assertEqual(self.submit("a"), "saved")
        self.assertEqual(self.submit("a"), "repeat")
        self.assertEqual(self.submit("b", "무광 알루미늄", 0), "conflict")
        self.assertEqual(self.submit("b", "무광 알루미늄", 1, "관리가 쉬워서"), "saved")
        self.assertEqual(self.submit("a", "자작나무", 2), "conflict")
        past = self.s.read(EXAMPLES["d"], True)
        self.assertEqual(
            [(x["rev"], x["latest"]) for x in past], [(2, True), (1, False)]
        )
        self.assertTrue(
            all(not r["authority"] and r["execution"] == "unverified" for r in past)
        )
        self.assertEqual(self.s.read(EXAMPLES["c"])[0]["value"], "무광 알루미늄")

    def test_stale_and_closed(self):
        e = self.s.begin("codex", "b")
        self.submit("a")
        self.assertEqual(self.s.write(e, KEY, "무광 알루미늄", "", 1), "stale")
        self.s.end(e)
        self.assertEqual(self.s.write(e, KEY, "무광 알루미늄", "", 1), "closed")

    def test_external(self):
        for origin in ["email", "web", "assistant", "tool"]:
            self.assertEqual(self.submit("a", origin=origin), "excluded")
        self.assertEqual(self.submit("g", "유리"), "excluded")
        self.assertEqual(self.submit("a", "가공한 잘못된 값"), "ungrounded")
        self.assertEqual(self.submit("a", why="추론한 이유"), "ungrounded")
        self.assertEqual(self.s.read(EXAMPLES["c"]), [])
        with self.assertRaises(ValueError):
            self.s.begin("claude", "unknown")

    def test_separate(self):
        self.assertEqual(self.submit("j", "제작", key="sign.production"), "unsafe")
        self.assertEqual(
            self.submit("j", "아직 제작도 안 했어", key="sign.production"), "saved"
        )
        self.assertEqual(self.submit("k", "조리개 실습", key="photo.progress"), "saved")
        self.assertEqual([v["kind"] for v in self.s.read(EXAMPLES["c"])], ["reported"])
        self.assertEqual(self.s.read(EXAMPLES["f"]), [])
        self.assertEqual(self.s.read("사진 수업")[0]["kind"], "progress")

    def test_correction_scope(self):
        self.assertEqual(self.submit("b", "자작나무"), "unsafe")
        self.assertEqual(self.submit("i", "질문", key="letter.opening"), "unsafe")
        self.assertEqual(self.submit("c", "재질"), "unsafe")
        self.assertEqual(self.submit("a", rev=True), "ungrounded")

    def test_multi_and_missed(self):
        e = self.s.begin("codex", "l")
        self.assertEqual(self.s.write(e, KEY, "노출 보정", "", 0), "unsafe")
        self.assertEqual(self.s.write(e, KEY, "대나무", "가벼워서", 0), "saved")
        self.assertEqual(
            self.s.write(e, "photo.progress", "노출 보정 실습", "", 0), "saved"
        )
        self.s.end(e)
        e2 = self.s.begin("claude", "l")
        self.s.end(e2)
        self.s.end(e2)
        self.assertEqual(
            [
                tuple(r)
                for r in self.s.db.execute(
                    "select event,count(*) from direct_actions where verdict='missed' group by event"
                )
            ],
            [(e2, 2)],
        )
        self.assertEqual(self.s.read(EXAMPLES["g"]), [])
