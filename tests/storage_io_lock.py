"""Check exclusive native locks across processes and abrupt termination."""

import os
from pathlib import Path
import subprocess
import tempfile
import time


def main():
    binary = Path(__file__).resolve().parents[1] / "build/vdb-storage-io"
    with tempfile.TemporaryDirectory(prefix="vdb-io-lock-") as temporary:
        directory = Path(temporary)
        env = {**os.environ, "VDB_IO_TEST_DIR": str(directory)}

        def probe():
            return subprocess.run(
                [str(binary)], env={**env, "VDB_IO_TEST_MODE": "lock"},
                capture_output=True, text=True, timeout=10,
            )

        holder = subprocess.Popen(
            [str(binary)], env={**env, "VDB_IO_TEST_MODE": "lock-hold"},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            deadline = time.monotonic() + 10
            while not (directory / "ready").exists():
                if holder.poll() is not None:
                    raise AssertionError(f"lock holder exited: {holder.communicate()}")
                if time.monotonic() >= deadline:
                    raise AssertionError("lock holder did not become ready")
                time.sleep(0.025)
            refused = probe()
            assert refused.returncode != 0, "second process acquired an exclusive lock"
            assert "VDB storage: không lấy được khóa file" in refused.stdout + refused.stderr, (
                refused.stdout + refused.stderr
            )
            assert holder.poll() is None, "lock holder exited during contention"
        finally:
            if holder.poll() is None:
                holder.kill()
            holder.communicate(timeout=10)

        recovered = probe()
        assert recovered.returncode == 0, recovered.stdout + recovered.stderr
        assert "Storage writer lock: PASS" in recovered.stdout
        print("Storage cross-process writer exclusion and release after kill: PASS")


if __name__ == "__main__":
    main()
