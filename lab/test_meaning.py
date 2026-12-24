"""승인 표현 강도를 새 CLI에서 확인한다. 별도의 합성 DB를 쓴다."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import shutil
from memory import Memory, now

BASE = Path(__file__).resolve().parent
cases = [
    ("claude", "아틀라스 색상은 초록으로 바꿀게.", "atlas.intent", "intent"),
    ("codex", "아틀라스 색상은 파랑으로 승인했어.", "atlas.choice", "approved"),
    ("claude", "아틀라스 상태 알려 줘.", None, None),
]
if __name__ == "__main__":
    os.umask(0o077)
    (BASE / "evidence").mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        host = Path(tmp)
        for f in ("session.py", "memory.py", "bridge.py"):
            shutil.copyfile(BASE / f, host / f)
        for agent, text, key, kind in cases:
            t = now()
            r = subprocess.run(
                [sys.executable, "-B", str(host / "session.py"), agent],
                cwd=host,
                input=text + "\n",
                text=True,
                capture_output=True,
                timeout=240,
            )
            m = Memory(host / "turns")
            facts = [
                list(x)
                for x in m.db.execute("SELECT k,value,kind FROM facts ORDER BY rowid")
            ]
            checks = r.returncode == 0 and (not key or m.head(key)["kind"] == kind)
            m.close()
            line = json.dumps(
                dict(
                    at=t,
                    agent=agent,
                    text=text,
                    answer=r.stdout.strip()[:420],
                    db=facts,
                    cli_exit=r.returncode,
                    db_check=checks,
                ),
                ensure_ascii=False,
            )
            print(line, flush=True)
            with (BASE / "evidence" / "meaning.jsonl").open("a") as f:
                f.write(line + "\n")
            if not checks:
                raise RuntimeError("의미 구분 검증 실패")
