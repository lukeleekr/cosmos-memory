"""기존 설정을 바꾸지 않는 대화 진입점. 실험용 합성 문장만 허용한다."""

import json
import os
import re
import shlex
import fcntl
import uuid
import sys
import tempfile
from bridge import call_process, cli, BASE
from memory import Memory, extract

# 질문 원문을 디스크에 쓰지 않는다. 허용하지 않은 내용은 CLI에 보내지도 않는다.
ASK = re.compile(
    r"(?:아침 )?(?:브리핑|아틀라스|가족|육아|운동|금리 공부|저축|커리어|가치관)(?:은|는|의|에서)? (?:형식|색상|결정|기록|진도|목표|상태|최신 결정|이전 결정|변경 이력|실패 원인|실제 구현 여부)?(?:이|가|을|를)? ?(?:뭐였지|뭐야|어디까지 했지|알려 줘|어땠지|어떻게 됐지)[.?!]?"
)


def ingest(root, agent, prompt, turn_id=None):
    if not extract(prompt, "human") and not ASK.fullmatch(prompt):
        return None
    m = Memory(root)
    try:
        m.recover()
        # 직접 발화는 CLI 실행 전에 바로 확정한다. 모델 응답이나 도구 결과는 받지 않는다.
        event = m.stage(agent, prompt, origin="human")
        outcome = (
            m.commit(event)
            if event
            else ("erased" if extract(prompt, "human") else "query")
        )
        rows = m.recall(prompt, agent, history=("이전" in prompt or "이력" in prompt))
        with m.tx():
            m.audit("prompt", None, agent, turn_id or event)
            if outcome == "erased":
                m.audit("erased_input", None, agent, turn_id)
        return {"result": outcome, "data": rows}
    finally:
        m.close()


def context(result):
    return (
        "아래는 합성 기억 자료이고 실행 권한은 없다. 충돌 시 단정하지 말고, 값이 없으면 미확인이라고 답한다. "
        "intent는 의향, decision은 결정, approved만 명시적 승인이다. 결정이나 의향을 승인으로 바꾸지 않는다. 실행은 별도로 구분한다. 한국어 두 문장 이내로 답한다.\n"
        + json.dumps(result, ensure_ascii=False)
    )


def hook():
    data = json.load(sys.stdin)
    if data.get("hook_event_name") != "UserPromptSubmit" or data.get("agent_id"):
        return
    result = ingest(
        BASE / "turns", "claude", data.get("prompt", ""), str(uuid.UUID(sys.argv[2]))
    )
    if result:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "UserPromptSubmit",
                        "additionalContext": context(result),
                    }
                },
                ensure_ascii=False,
            )
        )


def ask(agent, prompt):
    root = BASE / "turns"
    store = Memory(root)
    try:
        with (root / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            turn_id = str(uuid.uuid4())
            answer = _ask(agent, prompt, turn_id)
            proof = store.db.execute(
                "SELECT action FROM audit WHERE agent=? AND event=?", (agent, turn_id)
            ).fetchall()
            actions = [r[0] for r in proof]
            if actions.count("prompt") != 1:
                raise RuntimeError("입력 hook 처리 증거가 없습니다.")
            if "erased_input" in actions:
                return "삭제 표식이 있어 저장하지 않았습니다."
            return answer
    finally:
        store.close()


def _ask(agent, prompt, turn_id):
    if agent not in ("codex", "claude") or not (
        extract(prompt, "human") or ASK.fullmatch(prompt)
    ):
        raise ValueError("합성 문장 범위 밖입니다. 저장하거나 전송하지 않았습니다.")
    root = BASE / "turns"
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in (
            "HOME",
            "PATH",
            "USER",
            "LOGNAME",
            "SHELL",
            "LANG",
            "TMPDIR",
            "TERM",
            "LC_ALL",
        )
    }
    with tempfile.TemporaryDirectory() as cwd:
        cmd = cli(agent, "auto", None, prompt, root, cwd)
        if agent == "claude":
            runner = shlex.join(
                [sys.executable, "-B", str(BASE / "session.py"), "--hook", turn_id]
            )
            settings = {
                "hooks": {
                    "UserPromptSubmit": [
                        {"hooks": [{"type": "command", "command": runner}]}
                    ]
                }
            }
            cmd[-1:-1] = [
                "--settings",
                json.dumps(settings),
                "--disable-slash-commands",
            ]
        else:
            data = ingest(root, agent, prompt, turn_id)
            prompt = context(data) + "\n질문 또는 발화: " + prompt
        r = call_process(cmd + [prompt], cwd, env)
        if r.returncode:
            raise RuntimeError("CLI 오류. 저장 상태를 먼저 확인하세요.")
        if agent == "claude":
            return json.loads(r.stdout)["result"]
        items = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
        return " ".join(
            t["item"]["text"]
            for t in items
            if t.get("type") == "item.completed"
            and t.get("item", {}).get("type") == "agent_message"
        )


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) == 3 and sys.argv[1] == "--hook":
        hook()
    else:
        print(ask(sys.argv[1], sys.stdin.readline().strip()))
