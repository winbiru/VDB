#!/usr/bin/env python3
"""Serialize builds of each executable and publish only successful outputs."""
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    target = Path(sys.argv[1])
    dependencies = [Path(item) for item in sys.argv[2:sys.argv.index('--')]]
    command = sys.argv[sys.argv.index('--') + 1:]
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.with_name(target.name + '.build-lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if target.is_file() and os.access(target, os.X_OK):
            if all(dep.stat().st_mtime_ns <= target.stat().st_mtime_ns for dep in dependencies):
                return
        with tempfile.TemporaryDirectory(prefix='.native-', dir=target.parent) as directory:
            output = Path(directory) / target.name
            print(f'Building {target}', flush=True)
            subprocess.run([*command, '-o', str(output)], check=True)
            if not output.is_file() or not os.access(output, os.X_OK):
                raise RuntimeError(f'Compiler did not produce executable {target}')
            os.replace(output, target)


if __name__ == '__main__':
    main()
