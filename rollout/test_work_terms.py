"""Synthetic records only. Exercise the same checks used by the Mac CLI."""
import sqlite3
import unittest

import cm
import topic


class WorkTerms(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        cm.setup(self.db)

    def seed(self, name, scope="personal"):
        with self.db:
            self.db.execute(
                "insert into events values(?,?,?,?,?,?,?,?,?,?)",
                (scope, "a"*32, "NEW", "Codex", cm.today().isoformat(),
                 "fact", name, "연보라수첩", "", ""),
            )

    def run_action(self, action, title, value=None, raw="", tag="CM3"):
        args = [title] if value is None else ["Codex", "decision", title, value]
        with self.db:
            return topic.process(self.db, action, tag, args, raw, save=action == "observe")

    def test_shared_work_titles(self):
        self.seed("가상 물감 방식")
        title = "에이전트 작업 방식"
        self.assertIn(title, self.run_action("lookup", title))
        row = self.run_action("new", title, "두 단계로 나눈다")
        self.assertIn("CACHED", self.run_action("observe", title, raw=row))
        update = self.run_action("change", title, "세 단계로 나눈다", row)
        self.assertIn("CHECKED", self.run_action("check", title, raw=update))

    def test_status_report(self):
        self.seed("가상 퍼즐 완료")
        title = "작업 완료 보고"
        self.assertEqual(topic.plan(self.db, "CM3", title)["query"], title)
        row = self.run_action("new", title, "결과를 확인한다")
        self.assertIn("CACHED", self.run_action("observe", title, raw=row))

    def test_protected_titles_and_fragments(self):
        self.seed("가상 물감 방식")
        for key in ("방식", "가상 물감 방식", "작업 가상물감방식", "작업 물 감 방식",
                    "물감 작업 방식", "작업 방식 물감", "새 방식", "작업 새방식",
                    "작업 방 식", "작업 방식 새방식", "작업 방식 주소", "계좌 작업 방식"):
            with self.subTest(key=key), self.assertRaisesRegex(topic.Block, "PRIVACY"):
                self.run_action("lookup", key)

    def test_more_than_one_shared_word(self):
        self.seed("가상 퍼즐 보고 완료")
        with self.assertRaises(topic.Block):
            self.run_action("lookup", "작업 완료 보고")

    def test_only_reviewed_work_terms(self):
        for word in ("방식", "방법", "완료", "진행", "상태", "기준", "보고"):
            with self.subTest(word=word):
                self.db.execute("delete from events")
                self.seed("가상 종이접기 " + word)
                self.run_action("lookup", "검수 " + word)
                for title in (word, "새로운 " + word, "검수 " + word + "표", "검수 종이접기"):
                    with self.assertRaises(topic.Block):
                        self.run_action("lookup", title)

    def test_other_personal_title_can_still_block(self):
        self.seed("가상 물감 완료")
        with self.db:
            self.db.execute(
                "insert into events values(?,?,?,?,?,?,?,?,?,?)",
                ("personal", "b"*32, "NEW", "Claude", cm.today().isoformat(),
                 "fact", "가상 구슬 보관", "작은 상자", "", ""),
            )
        with self.assertRaises(topic.Block):
            self.run_action("lookup", "구슬 작업 완료 보고")

    def test_no_exception_for_whole_title(self):
        self.seed("완료")
        with self.assertRaises(topic.Block):
            self.run_action("lookup", "작업 완료 보고")

    def test_mac_always_protected(self):
        self.seed("가상 퍼즐 완료")
        self.seed("가상 물감 완료", "mac")
        with self.assertRaises(topic.Block):
            self.run_action("lookup", "작업 완료 보고")
        with self.assertRaises(topic.Block):
            self.run_action("new", "작업 완료 보고", "검토")

    def test_reverse_direction_stays_strict(self):
        self.seed("가상 퍼즐 완료", "notion3")
        with self.assertRaises(topic.Block):
            self.run_action("lookup", "작업 완료 보고", tag="CP1")

    def test_private_values_still_blocked(self):
        title = "작업 완료 보고"
        row = self.run_action("new", title, "연보라수첩")
        self.seed("가상 퍼즐 완료")
        for value in ("연보라수첩", "가상 퍼즐 완료", "비밀번호", "건강 기록"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_action("new", title, value)
        with self.assertRaises(ValueError):
            self.run_action("observe", title, raw=row)
        self.assertEqual(self.db.execute("select count(*) from events").fetchone()[0], 1)
