"""시작 순서 시험. 각 호출은 독립 실행기로 시작한다. 운영 프로세스는 다루지 않는다."""

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

from memory import Memory, now

ROOT = Path(__file__).resolve().parent
Q = "브리핑 형식이 뭐였지?"


def exercise(first, second, start, end):
    with tempfile.TemporaryDirectory() as temp:
        host = Path(temp)
        for module in ("session.py", "bridge.py", "memory.py"):
            shutil.copyfile(ROOT / module, host / module)
        db = Memory(host / "turns")
        seed = db.stage("fixture", f"브리핑은 {start}로 정리해 줘.", origin="human")
        assert db.commit(seed) == "recorded"
        db.close()
        for actor, prompt, expect, rev in [
            (first, Q, start, 1),
            (first, f"아침 브리핑은 {end}로 정리해 줘.", end, 2),
            (second, Q, end, 2),
        ]:
            stamp = now()
            # 한 번에 한 CLI만 PATH에 넣는다. 반대 CLI는 호출 감지용 실패 명령이다.
            other = "codex" if actor == "claude" else "claude"
            with tempfile.TemporaryDirectory() as binaries:
                bindir = Path(binaries)
                (bindir / actor).symlink_to(shutil.which(actor))
                (bindir / "node").symlink_to(shutil.which("node"))
                guard = bindir / other
                marker = host / "unexpected-call"
                env = dict(
                    os.environ,
                    PATH=str(bindir) + ":/usr/bin:/bin:/usr/sbin:/sbin",
                )
                guard.write_text(
                    "#!/bin/sh\ntouch " + shlex.quote(str(marker)) + "\nexit 91\n"
                )
                guard.chmod(0o700)
                proc = subprocess.run(
                    [sys.executable, "-B", str(host / "session.py"), actor],
                    cwd=host,
                    env=env,
                    input=prompt + "\n",
                    capture_output=True,
                    text=True,
                    timeout=245,
                )
            db = Memory(host / "turns")
            row = db.head("brief.format")
            activity = [
                list(x)
                for x in db.db.execute(
                    "select agent,action,k,rev from audit where at>=? order by seq",
                    (stamp,),
                )
            ]
            db.close()
            success = (
                proc.returncode == 0
                and not marker.exists()
                and row["value"] == expect
                and row["rev"] == rev
                and row["agent"] == ("fixture" if rev == 1 else first)
                and any(
                    x[0] == actor and x[1] == "recall" and x[3] == rev for x in activity
                )
                and (prompt != Q or (expect in proc.stdout and expect not in prompt))
            )
            result = dict(
                at=stamp,
                first=first,
                actor=actor,
                question=prompt,
                cli_exit=proc.returncode,
                other_invoked_by_path=marker.exists(),
                answer=proc.stdout.strip()[:260],
                activity=activity,
                latest=[row["agent"], row["rev"], row["value"]],
                passed=success,
            )
            line = json.dumps(result, ensure_ascii=False)
            with (ROOT / "evidence" / "order.jsonl").open("a") as f:
                f.write(line + "\n")
            print(line, flush=True)
            if not success:
                raise RuntimeError("시작 순서 시험 중단")


if __name__ == "__main__":
    os.umask(0o077)
    (ROOT / "evidence").mkdir(mode=0o700, exist_ok=True)
    exercise("claude", "codex", "세 줄", "표")
    exercise("codex", "claude", "표", "세 줄")
