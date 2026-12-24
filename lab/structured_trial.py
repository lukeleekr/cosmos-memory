"""MCP가 없는 경로. 기존 CLI의 응답 구조를 지정하고 대화한 에이전트가 고른 값만 저장한다."""

import json
import tempfile
from pathlib import Path
from bridge import call_process, cli
from direct import EXAMPLES, Ledger, POLICY, TOPICS
from probe_codex import BUNDLE, isolated
from memory import now


def obj(**fields):
    return dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )


STR = dict(type="string")
ITEM = obj(
    key=dict(type="string", enum=list(TOPICS)),
    value=STR,
    reason=STR,
    expected=dict(type="integer"),
)
FORMAT = obj(answer=STR, memories=dict(type="array", items=ITEM))
INSTRUCTION = (
    POLICY.replace(
        "capture로 각 항목을 바로 기록한다",
        "memories에 기록할 항목을 넣는다. 해당하지 않으면 빈 배열로 둔다. answer에 사용자에게 보일 답만 쓴다",
    )
    + " 키 목록 "
    + json.dumps(TOPICS, ensure_ascii=False)
)


def once(root, agent, sid):
    ledger = Ledger(root)
    prompt = EXAMPLES[sid]
    event = ledger.begin(agent, sid)
    refs = ledger.read(prompt, "처음" in prompt)
    info = dict(
        at=now(), agent=agent, source=sid, event=event, read=[r["rev"] for r in refs]
    )
    context = (
        INSTRUCTION
        + "\n자료 "
        + json.dumps(
            [
                {
                    k: r[k]
                    for k in (
                        "key",
                        "subject",
                        "rev",
                        "latest",
                        "value",
                        "reason",
                        "kind",
                        "execution",
                    )
                }
                for r in refs
            ],
            ensure_ascii=False,
        )
    )
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        cmd = cli(agent, "auto", None, "", root, work)[:-1]
        if agent == "codex":
            cmd[0] = BUNDLE
            (work / "AGENTS.md").write_text(context)
            schema = work / "reply.json"
            schema.write_text(json.dumps(FORMAT))
            cmd += ["-c", "features.apps=false", "--output-schema", str(schema)]
        else:
            cmd += [
                "--append-system-prompt",
                context,
                "--json-schema",
                json.dumps(FORMAT),
                "--disable-slash-commands",
            ]
        try:
            r = call_process(cmd + ["--", prompt], work, isolated())
            info["exit"] = r.returncode
            if r.returncode:
                raise ValueError("CLI")
            if agent == "claude":
                reply = json.loads(r.stdout)["structured_output"]
            else:
                items = [
                    json.loads(s)["item"]
                    for s in r.stdout.splitlines()
                    if s.startswith("{")
                    and json.loads(s).get("type") == "item.completed"
                ]
                reply = json.loads(
                    [x["text"] for x in items if x.get("type") == "agent_message"][-1]
                )
            info["answer"] = reply["answer"][:420]
            info["actions"] = [ledger.write(event, **x) for x in reply["memories"]]
            info["new"] = [
                dict(x)
                for x in ledger.db.execute(
                    "select key,rev,value,reason,kind,agent,prev from direct_versions where event=?",
                    (event,),
                )
            ]
        except (KeyError, ValueError, TypeError, IndexError) as exc:
            info["error"] = type(exc).__name__
        finally:
            ledger.end(event)
            ledger.m.close()
            print(json.dumps(dict(info, end=now()), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        for a, s in [
            ("codex", "a"),
            ("claude", "c"),
            ("claude", "b"),
            ("codex", "d"),
            ("codex", "h"),
        ]:
            once(Path(root), a, s)
