"""두 주제가 담긴 하나의 직접 발화에서 누락과 무관한 주제 노출을 점검한다."""

import tempfile
from pathlib import Path
from direct_trial import run

if __name__ == "__main__":
    for a, b in [("claude", "codex"), ("codex", "claude")]:
        with tempfile.TemporaryDirectory() as td:
            for agent, s in [(a, "l"), (b, "m"), (b, "c")]:
                run(Path(td), agent, s)
    with tempfile.TemporaryDirectory() as td:
        for a, s in [("codex", "e"), ("claude", "f")]:
            run(Path(td), a, s)
