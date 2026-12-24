"""단발성 Codex hook 테스트. 사용자 설정, trust, 네트워크 서비스 변경 없음."""

from bridge import call_process, cli
from memory import now
import json
import os
import tempfile
from pathlib import Path

BUNDLE = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"


def isolated():
    return {
        k: v
        for k, v in os.environ.items()
        if k
        in "HOME PATH USER LOGNAME SHELL LANG TMPDIR TERM LC_ALL XDG_CONFIG_HOME".split()
    }


def probe(binary):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        cmd = cli("codex", "auto", None, "", root, root)
        cmd[0] = binary
        assert cmd.pop() == "--"
        hook = "printf 1 > ran.txt"
        cmd.extend(
            [
                "-c",
                "features.hooks=true",
                "-c",
                f'hooks.UserPromptSubmit=[{{hooks=[{{type="command",command="{hook}"}}]}}]',
                "--",
                "한 글자로 네라고만 답해 줘.",
            ]
        )
        start = now()
        r = call_process(cmd, td, isolated())
        print(
            json.dumps(
                dict(
                    at=start,
                    binary=binary,
                    exit=r.returncode,
                    hook_ran=(root / "ran.txt").exists(),
                    answer_ok="네" in r.stdout,
                    diagnostics=[
                        s[:150]
                        for s in r.stderr.splitlines()
                        if "hook" in s.lower() and "token" not in s.lower()
                    ][:2],
                ),
                ensure_ascii=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    for binary in ["codex", BUNDLE]:
        probe(binary)
