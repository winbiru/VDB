"""Check concurrent builds, incremental reuse, and failed publication."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory(prefix='vdb-build-test-') as directory:
    work = Path(directory)
    source = work / 'source'
    target = work / 'program'
    compiler = work / 'compiler.py'
    log = work / 'invocations'
    source.write_text('first')
    compiler.write_text('''import pathlib, sys, time
source, log, _, output = map(pathlib.Path, sys.argv[1:])
with log.open('a') as handle:
    handle.write('build\\n')
time.sleep(0.1)
output.write_text(source.read_text())
output.chmod(0o700)
if source.read_text() == 'fail':
    sys.exit(1)
''')
    command = [sys.executable, ROOT / 'distribution/build-native.py', target, source,
               compiler, '--', sys.executable, compiler, source, log]
    first = subprocess.Popen(command)
    second = subprocess.Popen(command)
    assert first.wait() == second.wait() == 0
    assert target.read_text() == 'first'
    assert log.read_text().splitlines() == ['build']
    subprocess.run(command, check=True)
    assert log.read_text().splitlines() == ['build']
    time.sleep(.02)
    source.write_text('fail')
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert target.read_text() == 'first'
    time.sleep(.02)
    source.write_text('second')
    subprocess.run(command, check=True)
    assert target.read_text() == 'second' and os.access(target, os.X_OK)
    assert len(log.read_text().splitlines()) == 3
    assert not list(work.glob('.native-*'))
print('Native build publication: PASS')
