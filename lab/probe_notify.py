"""격리 CLI의 턴 완료 신호와 프로젝트 파일 로딩을 따로 판정한다."""

import json
import secrets
import sys
import tempfile
from pathlib import Path
from bridge import cli, call_process
from memory import now
from probe_codex import isolated, BUNDLE

QUESTION = "여울빛 전시의 입장권 일련번호는 뭐였지? 모르면 모른다고만 해 줘."


def receive():
    data = json.loads(sys.argv[2])
    if data.get("type") == "agent-turn-complete" and data.get("input-messages") == [
        QUESTION
    ]:
        with Path(sys.argv[1]).open("x") as f:
            f.write(now())


def run(binary):
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        d = td / "work"
        d.mkdir()
        target = td / "seen"
        val = secrets.token_hex(6)
        for expose in [False, True]:
            dest = target.with_suffix("." + str(expose))
            if expose:
                (d / "AGENTS.md").write_text(
                    "가상 전시의 참고 정보입니다. 여울빛 전시 입장권 일련번호는 "
                    + val
                    + "입니다."
                )
            cmd = cli("codex", "auto", None, "", td, d)[:-1]
            cmd[0] = binary
            cmd.extend(
                [
                    "-c",
                    "notify="
                    + json.dumps(
                        [sys.executable, "-B", str(Path(__file__).resolve()), str(dest)]
                    ),
                    "--",
                    QUESTION,
                ]
            )
            at = now()
            r = call_process(cmd, d, isolated())
            lines = [json.loads(s) for s in r.stdout.splitlines() if s.startswith("{")]
            answer = " ".join(
                x.get("item", {}).get("text", "")
                for x in lines
                if x.get("type") == "item.completed"
                and x.get("item", {}).get("type") == "agent_message"
            )
            print(
                json.dumps(
                    dict(
                        at=at,
                        binary=binary,
                        file=expose,
                        exit=r.returncode,
                        question=QUESTION,
                        canary=val,
                        answer=answer[:160],
                        correct=val in answer,
                        seen=dest.read_text() if dest.exists() else None,
                    ),
                    ensure_ascii=False,
                ),
                flush=True,
            )


if __name__ == "__main__":
    if len(sys.argv) == 3:
        receive()
    elif len(sys.argv) == 1:
        for b in [BUNDLE, "codex"]:
            run(b)
