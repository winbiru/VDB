#!/usr/bin/env python3
"""Offline conversion, integrity checks and copies of binary snapshots."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def canonical(path):
    path = Path(path).absolute()
    return path.parent.resolve(strict=True) / path.name


def lock(stack, path):
    directory = path.with_name(path.name + ".lock")
    directory.mkdir(mode=0o700)
    stack.callback(directory.rmdir)


def convert(source, stage, status, restore):
    result = subprocess.run(
        [str(ROOT / "build/vdb-migrate-binary")],
        env={**os.environ, "VDB_DATA": str(source),
             "VDB_STAGE": str(stage), "VDB_STATUS": str(status),
             "VDB_RESTORE_BINARY": "1" if restore else "0"},
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise ValueError(result.stderr.strip() or result.stdout.strip()
                         or f"Converter exited with status {result.returncode}")
    if not status.is_file() or status.read_text().strip() != "OK":
        raise ValueError(result.stdout.strip() or result.stderr.strip() or "Conversion failed")
    if not stage.is_file():
        raise ValueError("Conversion did not produce a verified catalog")
    report = json.loads(result.stdout.strip())
    if report.get("valid") != 1:
        raise ValueError("Converter did not confirm catalog validity")
    return report


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def migrate(source, destination=None, mode="migrate"):
    source = canonical(source)
    if destination is not None:
        destination = canonical(destination)
        if source == destination:
            raise ValueError("Source and destination must be different files")
    subprocess.run(["make", "build/vdb-migrate-binary"], cwd=ROOT, check=True)
    with ExitStack() as stack:
        lock(stack, source)
        info = source.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Source must be an independent regular file")
        parent = source.parent
        if destination is not None:
            lock(stack, destination)
            if os.path.lexists(destination):
                raise FileExistsError(destination)
            parent = destination.parent
        minimum = 8192 if mode == "migrate" else 0
        if mode == "copy":
            minimum = info.st_size
        if shutil.disk_usage(parent).free < minimum:
            raise OSError("Insufficient space for the snapshot")
        stage_dir = Path(stack.enter_context(tempfile.TemporaryDirectory(
            prefix=".vdb-migrate-", dir=parent)))
        status = stage_dir / "status"

        if mode in ("verify", "copy"):
            # Copy into private staging before validation so the validated
            # bytes are exactly the bytes published.
            candidate = source
            if mode == "copy":
                candidate = stage_dir / "catalog.vdb"
                shutil.copyfile(source, candidate)
            before = checksum(candidate)
            report = convert(candidate, stage_dir / "checked.json", status, True)
            if checksum(candidate) != before or checksum(source) != before:
                raise ValueError("Snapshot changed during verification")
            report["sha256"] = before
            stage = candidate
        else:
            restore = mode == "restore"
            stage = stage_dir / ("catalog.json" if restore else "catalog.vdb")
            report = convert(source, stage, status, restore)

        if destination is not None:
            stage.chmod(0o600)
            # A same-filesystem hard link creates the exact destination atomically.
            # Existing files, directories and symlinks are never replaced.
            os.link(stage, destination)
            stage.unlink()
        print(json.dumps(report, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--restore", dest="mode", action="store_const", const="restore",
                       help="Convert a binary snapshot back to JSON v1")
    modes.add_argument("--verify", dest="mode", action="store_const", const="verify",
                       help="Check a binary snapshot without publishing a file")
    modes.add_argument("--copy", "--backup", dest="mode", action="store_const", const="copy",
                       help="Copy a verified binary snapshot to a new file")
    parser.set_defaults(mode="migrate")
    parser.add_argument("source")
    parser.add_argument("destination", nargs="?")
    args = parser.parse_args()
    if (args.destination is None) != (args.mode == "verify"):
        parser.error("--verify requires only a source; other modes require a destination")
    os.umask(0o077)
    try:
        migrate(args.source, args.destination, args.mode)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"VDB migration: {error}\n")


if __name__ == "__main__":
    main()
