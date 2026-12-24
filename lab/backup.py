"""격리 DB용 암호화 스냅숏. 키와 삭제 원장은 백업과 별도로 관리한다."""

import os
from pathlib import Path
import sqlite3
from cryptography.fernet import Fernet
from memory import Memory, KEYS


def snapshot(store, key, dest):
    data = Fernet(key).encrypt(store.db.serialize())
    with os.fdopen(
        os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
    ) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def restore(archive, key, destination, *, ledger):
    # 반드시 최신 삭제 원장을 제시한다. 원장을 잃었을 때 복원하지 않는다.
    if not isinstance(ledger, Memory):
        raise ValueError("삭제 원장 필요")
    with ledger.tx():
        if ledger.db.execute("SELECT 1 FROM audit WHERE action='restore'").fetchone():
            raise ValueError("복원용 사본을 삭제 원장으로 사용할 수 없습니다")
        removed = {r[0] for r in ledger.db.execute("SELECT k FROM erased")}
        if not removed <= KEYS:
            raise ValueError("삭제 원장 불일치")
        plain = Fernet(key).decrypt(Path(archive).read_bytes())
        src = sqlite3.connect(":memory:", isolation_level=None)
        try:
            src.deserialize(plain)
            if (
                src.execute("SELECT uuid FROM lineage").fetchone()[0]
                != ledger.db.execute("SELECT uuid FROM lineage").fetchone()[0]
            ):
                raise ValueError("다른 DB의 삭제 원장")
            if src.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("무결성")
            for table in (
                "facts",
                "queue",
                "candidates",
                "audit",
                "releases",
                "erased",
            ):
                src.execute(f"SELECT k FROM {table} LIMIT 0")
            # 원본을 덮어쓰지 않는다. 삭제한 값은 디스크로 내보내기 전에 제거한다.
            src.execute("PRAGMA secure_delete=ON")
            for k in removed:
                for table in ("facts", "queue", "candidates", "audit", "releases"):
                    src.execute(f"DELETE FROM {table} WHERE k=?", (k,))
            src.execute("VACUUM")
            Path(destination).mkdir(mode=0o700, exist_ok=False)
            dest = Memory(destination)
            try:
                src.backup(dest.db)
                for k in removed:
                    dest.erase(k)
                with dest.tx():
                    dest.audit("restore", None, "owner")
                return dest
            except BaseException:
                dest.close()
                raise
        finally:
            src.close()
