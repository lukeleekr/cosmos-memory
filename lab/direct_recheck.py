"""대상 범위와 외부 자료 차단을 변경한 후 양방향 회수 재검사."""

import tempfile
from pathlib import Path
from direct_trial import run

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        for a, s in [
            ("claude", "e"),
            ("codex", "i"),
            ("claude", "f"),
            ("codex", "a"),
            ("claude", "b"),
            ("codex", "g"),
            ("codex", "d"),
        ]:
            run(Path(td), a, s)
