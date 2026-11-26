"""Exercise real OS write failures against disposable VDB raw-I/O fixtures."""

import errno
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib


def main():
    if os.name != "posix":
        raise SystemExit("POSIX file-size/permission fault test requires POSIX")
    import resource
    import signal

    binary = Path(__file__).resolve().parents[1] / "build/vdb-storage-io"

    def run(directory, before_exec=None, mode="raw"):
        return subprocess.run(
            [str(binary)],
            env={**os.environ, "VDB_IO_TEST_DIR": str(directory), "VDB_IO_TEST_MODE": mode},
            preexec_fn=before_exec,
            restore_signals=False,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def require_errno(result, number):
        diagnostic = result.stdout + result.stderr
        if result.returncode == 0 or f'"errno": {number}' not in diagnostic:
            raise AssertionError(f"expected errno {number}, exit={result.returncode}: {diagnostic}")

    def limit_file_size():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (2, 2))

    def limit_wal_size():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (4200, 4200))

    with tempfile.TemporaryDirectory(prefix="vdb-io-fault-") as temporary:
        directory = Path(temporary)
        limited = directory / "limited"
        limited.mkdir()
        require_errno(run(limited, limit_file_size), errno.EFBIG)
        assert (limited / "data").read_bytes() == b"\x00\x01"
        print("Storage OS partial write and EFBIG propagation: PASS")

        missing = directory / "missing"
        require_errno(run(missing), errno.ENOENT)
        assert not missing.exists()
        print("Storage missing parent and ENOENT propagation: PASS")

        if os.geteuid() == 0:
            print("Storage permissions: SKIP (root)")
        else:
            protected = directory / "protected"
            protected.mkdir()
            data = protected / "data"
            data.write_bytes(b"preserved")
            data.chmod(0o444)
            try:
                require_errno(run(protected), errno.EACCES)
                assert data.read_bytes() == b"preserved"
                print("Storage permission failure and source preservation: PASS")
            finally:
                data.chmod(0o600)

        if "--raw-only" not in sys.argv:
            wal_limited = directory / "wal-limited"
            wal_limited.mkdir()
            require_errno(run(wal_limited, limit_wal_size, "commit-fault"), errno.EFBIG)
            data = (wal_limited / "commit-data").read_bytes()
            expected = bytearray(4096)
            expected[:8] = b"VDBPAGE1"
            expected[8] = 2
            expected[12:16] = (4096).to_bytes(4, "little")
            expected[16:20] = (1).to_bytes(4, "little")
            expected[40:56] = bytes(range(1, 17))
            expected[36:40] = zlib.crc32(expected).to_bytes(4, "little")
            assert data == expected, "WAL failure modified data before commit"
            wal = (wal_limited / "commit-wal").read_bytes()
            assert len(wal) == 4200 and wal[:8] == b"VDBWAL01"
            assert wal[68] == 1 and wal[108] == 2, "expected BEGIN and partial PAGE_IMAGE"
            assert not (wal_limited / "commit-wal.stage").exists()
            print("Storage partial WAL write leaves data unchanged: PASS")


if __name__ == "__main__":
    main()
