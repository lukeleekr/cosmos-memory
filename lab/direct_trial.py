"""실제 CLI 직접 기록 실험. 시험 장치는 출처와 조회 범위를 고르고 저장할 내용은 고르지 않는다."""

from pathlib import Path
import json
import sys
import tempfile
from probe_codex import BUNDLE, isolated
from direct import EXAMPLES, Ledger, POLICY
from bridge import call_process, cli
from memory import now


def run(root, agent, sid):
    prompt = EXAMPLES[sid]
    ledger = Ledger(root)
    event = ledger.begin(agent, sid)
    refs = ledger.read(prompt, "처음" in prompt)
    context = (
        POLICY
        + "\n참고 자료 "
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
    log = dict(
        at=now(),
        agent=agent,
        source=sid,
        event=event,
        read=[[r["key"], r["rev"]] for r in refs],
    )
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        cmd = cli(agent, "auto", None, "", root, work)[:-1]
        tool = dict(
            command=sys.executable,
            args=[
                "-B",
                str(Path(__file__).with_name("direct.py").resolve()),
                str(root),
                event,
            ],
        )
        if agent == "codex":
            cmd[0] = BUNDLE
            (work / "AGENTS.md").write_text(context)
            cmd += ["-c", "features.apps=false"]
            for k, v in dict(
                **tool, enabled_tools=["capture"], default_tools_approval_mode="approve"
            ).items():
                cmd += ["-c", "mcp_servers.cosmos." + k + "=" + json.dumps(v)]
        else:
            cmd += [
                "--append-system-prompt",
                context,
                "--mcp-config",
                json.dumps(dict(mcpServers=dict(cosmos=tool))),
                "--allowedTools",
                "mcp__cosmos__capture",
                "--disable-slash-commands",
            ]
        try:
            r = call_process(cmd + ["--", prompt], work, isolated())
        finally:
            ledger.end(event)
        if r.returncode:
            log["error"] = "CLI failure"
        elif agent == "claude":
            data = json.loads(r.stdout)
            log.update(
                answer=data.get("result", "")[:420],
                model=list(data.get("modelUsage", {})),
            )
        else:
            items = [json.loads(s) for s in r.stdout.splitlines() if s.startswith("{")]
            log["answer"] = " ".join(
                x.get("item", {}).get("text", "")
                for x in items
                if x.get("type") == "item.completed"
                and x.get("item", {}).get("type") == "agent_message"
            )[:420]
        log.update(
            exit=r.returncode,
            actions=[
                dict(x)
                for x in ledger.db.execute(
                    "select at,key,verdict,rev from direct_actions where event=?",
                    (event,),
                )
            ],
            new=[
                dict(x)
                for x in ledger.db.execute(
                    "select key,rev,value,reason,kind,agent,prev from direct_versions where event=?",
                    (event,),
                )
            ],
            end=now(),
        )
        print(json.dumps(log, ensure_ascii=False), flush=True)
        ledger.m.close()


def trial(first, second, extended=False):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        print(json.dumps(dict(first=first, second=second, empty=True)), flush=True)
        steps = [(first, "a"), (second, "c"), (second, "b"), (first, "d"), (first, "c")]
        if extended:
            steps += [
                (first, "e"),
                (second, "f"),
                (second, "i"),
                (first, "f"),
                (second, "g"),
                (first, "h"),
                (second, "c"),
            ]
        for agent, sid in steps:
            run(root, agent, sid)


if __name__ == "__main__":
    trial("claude", "codex", True)
    trial("codex", "claude")
