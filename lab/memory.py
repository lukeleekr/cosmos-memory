"""COSMOS 격리 실험. 신뢰한 로컬 입력에서 허용한 사실만 구조화한다."""

import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import re
import sqlite3
import unicodedata
import uuid

# 문장 전체와 출력 어휘를 제한한다. 원문과 임의 필드는 저장하지 않는다.
RULES = [
    (
        "brief.format",
        r"(?:나는 |앞으로 )?(?:실험 |아침 )?브리핑(?:은|는|을|를) (표|세 줄|한 문단|목록)(?:로|으로|가|이)? (?:정리해 줘|써 줘|보여 줘|좋아|선호해|바꿔 줘)",
        "preference",
    ),
    (
        "atlas.choice",
        r"(?:이제 |앞으로 )?아틀라스(?:의)? (?:색상|기본색)(?:은|을) (파랑|초록|보라|주황)(?:으로|로) 승인했어",
        "approved",
    ),
    (
        "atlas.choice",
        r"(?:이제 |앞으로 )?아틀라스(?:의)? (?:색상|기본색)(?:은|을) (파랑|초록|보라|주황)(?:으로|로) (?:결정했어|변경했어)",
        "decision",
    ),
    (
        "atlas.intent",
        r"(?:이제 |앞으로 )?아틀라스(?:의)? (?:색상|기본색)(?:은|을) (파랑|초록|보라|주황)(?:으로|로) (?:바꿀게|승인할게|변경할게)",
        "intent",
    ),
    (
        "atlas.reason",
        r"아틀라스 색상을 고른 이유는 (가독성|인쇄 품질|접근성)이야",
        "reason",
    ),
    (
        "atlas.delivery",
        r"아틀라스는 (아직 미구현|구현 중|배포 완료)(?:이야|야)",
        "reported",
    ),
    (
        "atlas.lesson",
        r"아틀라스에서 (동시 쓰기|중복 발송|재시도) 때문에 실패했어",
        "failure",
    ),
    ("family.milestone", r"우리 아이가 오늘 처음 (걸었어|웃었어|뒤집었어)", "fact"),
    ("health.exercise", r"이번 주 운동은 (수영|산책|달리기)(?:이야|야)", "fact"),
    (
        "study.rates",
        r"(?:오늘 )?금리 공부는 (듀레이션|스왑|선도금리)까지 마쳤어",
        "progress",
    ),
    ("finance.goal", r"올해 저축 목표는 (여행|교육|비상금)(?:이야|야)", "goal"),
    ("career.goal", r"내 커리어 목표는 (리서치|세일즈|개발)(?:이야|야)", "goal"),
    (
        "profile.value",
        r"나는 (자율성|정확성|호기심)(?:을|를) 중요하게 생각해",
        "preference",
    ),
]
ALIASES = {
    "brief": ("브리핑", "brief"),
    "atlas": ("아틀라스", "atlas"),
    "family": ("가족", "아이", "육아", "성장"),
    "health": ("건강", "운동"),
    "study": ("금리", "학습", "공부"),
    "finance": ("저축", "재무"),
    "career": ("커리어", "진로"),
    "profile": ("가치관", "중요하게"),
}
AGENTS = {"claude", "codex", "gemini", "fixture"}
KEYS = {k for k, _, _ in RULES}


def extract(text, origin):
    if origin != "human" or not isinstance(text, str) or len(text) > 240:
        return None
    clean = unicodedata.normalize("NFC", text).strip()
    for key, pattern, kind in RULES:
        match = re.fullmatch(pattern + r"[.!]?", clean)
        if match:
            return key, match[1], kind
    return None


def topics(text):
    clean = unicodedata.normalize("NFC", text).casefold()
    words = re.findall(r"[가-힣a-z0-9]+", clean)
    suffixes = (
        "",
        "은",
        "는",
        "이",
        "가",
        "을",
        "를",
        "의",
        "와",
        "과",
        "에",
        "로",
        "에서",
        "까지",
        "만",
        "도",
        "이랑",
        "하고",
        "중",
        "엔",
        "은요",
        "인가요",
    )
    return [
        key
        for key, names in ALIASES.items()
        if any(
            w.startswith(n) and w[len(n) :] in suffixes for n in names for w in words
        )
    ][:3]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS lineage(id INTEGER PRIMARY KEY CHECK(id=1),uuid TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS facts(
 k TEXT, rev INTEGER, value TEXT, kind TEXT, source TEXT, agent TEXT, event TEXT UNIQUE,
 effective TEXT, created TEXT, confirmed TEXT, reverted_from INTEGER, PRIMARY KEY(k,rev));
CREATE TABLE IF NOT EXISTS queue(
 event TEXT PRIMARY KEY,k TEXT,value TEXT,kind TEXT,agent TEXT,source TEXT,
 effective TEXT,expected INTEGER,result TEXT);
CREATE TABLE IF NOT EXISTS audit(
 seq INTEGER PRIMARY KEY,at TEXT,action TEXT,k TEXT,agent TEXT,event TEXT,rev INTEGER);
CREATE TABLE IF NOT EXISTS erased(k TEXT PRIMARY KEY,at TEXT);
CREATE TABLE IF NOT EXISTS releases(k TEXT,rev INTEGER,at TEXT,artifact_sha256 TEXT,
 PRIMARY KEY(k,rev));
CREATE TABLE IF NOT EXISTS candidates(k TEXT,value TEXT,origin TEXT,agent TEXT,at TEXT,
 UNIQUE(k,value,origin,agent));
CREATE INDEX IF NOT EXISTS by_status ON queue(result);
"""


class Memory:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = self.root.lstat()
        if self.root.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise PermissionError("전용 0700 디렉터리만 허용")
        self.path = self.root / "lab.sqlite"
        if self.path.is_symlink():
            raise PermissionError("symlink")
        self.db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        self.path.chmod(0o600)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(SCHEMA)
        if not self.db.execute("SELECT 1 FROM lineage").fetchone():
            self.db.execute(
                "INSERT OR IGNORE INTO lineage VALUES(1,?)", (str(uuid.uuid4()),)
            )

    def close(self):
        self.db.close()

    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def audit(self, action, key, agent, event=None, rev=None):
        self.db.execute(
            "INSERT INTO audit(at,action,k,agent,event,rev) VALUES(?,?,?,?,?,?)",
            (now(), action, key, agent, event, rev),
        )

    def head(self, key):
        return self.db.execute(
            "SELECT * FROM facts WHERE k=? ORDER BY rev DESC LIMIT 1", (key,)
        ).fetchone()

    def stage(self, agent, text, *, origin, effective=None, event=None):
        if agent not in AGENTS:
            raise ValueError("agent")
        claim = extract(text, origin)
        if not claim:
            return None
        k, value, kind = claim
        event = str(uuid.UUID(event)) if event else str(uuid.uuid4())
        moment = dt.datetime.fromisoformat(effective or now())
        if not moment.tzinfo:
            raise ValueError("timezone")
        when = moment.astimezone(dt.timezone.utc).isoformat(timespec="microseconds")
        if when > now():
            raise ValueError("future")
        with self.tx():
            if self.db.execute("SELECT 1 FROM erased WHERE k=?", (k,)).fetchone():
                return None
            old = self.db.execute(
                "SELECT * FROM queue WHERE event=?", (event,)
            ).fetchone()
            if old:
                if (old["k"], old["value"], old["agent"], old["kind"]) != (
                    k,
                    value,
                    agent,
                    kind,
                ) or (effective and when != old["effective"]):
                    raise ValueError("event mismatch")
                return event
            head = self.head(k)
            self.db.execute(
                "INSERT INTO queue VALUES(?,?,?,?,?,?,?,?,NULL)",
                (
                    event,
                    k,
                    value,
                    kind,
                    agent,
                    "user",
                    when,
                    head["rev"] if head else 0,
                ),
            )
            self.audit("stage", k, agent, event)
        return event

    def commit(self, event):
        if not event:
            return "ignored"
        with self.tx():
            row = self.db.execute(
                "SELECT * FROM queue WHERE event=?", (event,)
            ).fetchone()
            if not row:
                return "missing"
            if row["result"]:
                return row["result"]
            k, v, t, agent = (row[x] for x in ("k", "value", "effective", "agent"))
            current = self.head(k)
            n = current["rev"] if current else 0
            if current and t < current["confirmed"]:
                result = "stale"
            elif current and current["value"] == v and current["kind"] == row["kind"]:
                self.db.execute(
                    "UPDATE facts SET confirmed=? WHERE k=? AND rev=?", (t, k, n)
                )
                result = "confirmed"
            elif current and (t == current["confirmed"] or row["expected"] != n):
                result = "conflict"
            else:
                n += 1
                self.db.execute(
                    "INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?,?,NULL)",
                    (k, n, v, row["kind"], row["source"], agent, event, t, now(), t),
                )
                result = "recorded"
            if result in {"recorded", "confirmed"}:
                self.db.execute(
                    """UPDATE queue SET result='superseded'
                    WHERE k=? AND result='conflict' AND effective<?""",
                    (k, t),
                )
            self.db.execute("UPDATE queue SET result=? WHERE event=?", (result, event))
            self.audit(result, k, agent, event, n)
            return result

    def recover(self):
        events = self.db.execute(
            "SELECT event FROM queue WHERE result IS NULL ORDER BY rowid"
        ).fetchall()
        return [self.commit(r[0]) for r in events]

    def candidate(self, agent, key, value, origin):
        if agent not in AGENTS or origin not in {"inference", "proposal", "external"}:
            raise ValueError("origin")
        if key != "atlas.choice" or value not in ("파랑", "초록", "주황", "보라"):
            raise ValueError("vocabulary")
        with self.tx():
            if self.db.execute("SELECT 1 FROM erased WHERE k=?", (key,)).fetchone():
                return False
            self.db.execute(
                "INSERT OR IGNORE INTO candidates VALUES(?,?,?,?,?)",
                (key, value, origin, agent, now()),
            )
            self.audit("candidate", key, agent)
        return True

    def verify_lab_release(self, expected):
        """소유자 전용 합성 배포 확인. 저장된 승인으로 실행하거나 경로를 입력받지 않는다."""
        import hashlib

        with self.tx():
            current = self.head("atlas.choice")
            if not current or current["rev"] != expected:
                raise ValueError("version")
            artifact = self.root / "atlas.demo"
            if (
                artifact.is_symlink()
                or not artifact.is_file()
                or artifact.stat().st_size > 80
            ):
                raise ValueError("artifact")
            payload = artifact.read_bytes()
            if payload != f"{expected}|{current['value']}".encode():
                raise ValueError("mismatch")
            self.db.execute(
                "INSERT OR IGNORE INTO releases VALUES(?,?,?,?)",
                ("atlas.choice", expected, now(), hashlib.sha256(payload).hexdigest()),
            )
            self.audit("observed_lab_artifact", "atlas.choice", "owner", rev=expected)

    def recall(self, query, agent, history=False):
        if agent not in AGENTS:
            raise ValueError("agent")
        unique = []
        older = []
        with self.tx():
            for topic in topics(query):
                for k in sorted(KEYS):
                    if not k.startswith(topic + "."):
                        continue
                    rows = self.db.execute(
                        "SELECT * FROM facts WHERE k=? ORDER BY rev DESC LIMIT ?",
                        (k, 10 if history else 1),
                    ).fetchall()
                    if not rows:
                        continue
                    conflict = (
                        self.db.execute(
                            "SELECT 1 FROM queue WHERE k=? AND result='conflict'", (k,)
                        ).fetchone()
                        is not None
                    )
                    for i, r in enumerate(rows):
                        item = dict(
                            r,
                            latest=(i == 0),
                            conflict=conflict,
                            execution="unverified",
                            authority=False,
                        )
                        receipt = self.db.execute(
                            "SELECT at,artifact_sha256 FROM releases WHERE k=? AND rev=?",
                            (k, r["rev"]),
                        ).fetchone()
                        if receipt:
                            item.update(execution="lab_observed", receipt=dict(receipt))
                        (older if i else unique).append(item)
            out = []
            for item in unique + older:
                if len(json.dumps(out + [item], ensure_ascii=False)) > 2960:
                    out[0]["truncated"] = True
                    break
                out.append(item)
                self.audit(
                    "history" if history else "recall",
                    item["k"],
                    agent,
                    rev=item["rev"],
                )
        return out

    def rollback(self, key, revision, expected):
        with self.tx():
            old = self.db.execute(
                "SELECT * FROM facts WHERE k=? AND rev=?", (key, revision)
            ).fetchone()
            current = self.head(key)
            if not old or current["rev"] != expected or revision >= expected:
                raise ValueError("version")
            event, t = str(uuid.uuid4()), now()
            self.db.execute(
                "INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    key,
                    expected + 1,
                    old["value"],
                    "restored" if old["kind"] == "approved" else old["kind"],
                    "rollback",
                    "owner",
                    event,
                    t,
                    t,
                    t,
                    revision,
                ),
            )
            self.db.execute(
                "UPDATE queue SET result='superseded' WHERE k=? AND result='conflict'",
                (key,),
            )
            self.audit("rollback", key, "owner", event, expected + 1)

    def erase(self, key):
        if key not in KEYS:
            raise ValueError("key")
        linked = {"atlas.choice", "atlas.intent"}
        targets = sorted(linked) if key in linked else [key]
        with self.tx():
            for target in targets:
                for table in ("facts", "queue", "candidates", "audit", "releases"):
                    self.db.execute(f"DELETE FROM {table} WHERE k=?", (target,))
                self.db.execute(
                    "INSERT OR IGNORE INTO erased VALUES(?,?)", (target, now())
                )
                self.audit("erase", target, "owner")
