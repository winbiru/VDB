"""Exercise native WAL database fixtures in isolated disposable directories."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    for name in sys.argv[1:] or ["database"]:
        if name not in ("database", "create"):
            raise ValueError(f"Unknown fixture: {name}")
        with tempfile.TemporaryDirectory(prefix=f"vdb-storage-{name}-") as directory:
            subprocess.run(
                [str(ROOT / f"build/vdb-storage-{name}")],
                env={**os.environ, "VDB_IO_TEST_DIR": directory},
                cwd=ROOT,
                check=True,
            )


if __name__ == "__main__":
    main()
