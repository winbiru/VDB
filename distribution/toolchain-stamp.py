#!/usr/bin/env python3
"""Refresh a dependency stamp only when compiler/runtime inputs change."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def main():
    output = Path(sys.argv[1])
    executable = shutil.which(sys.argv[2])
    if executable is None:
        raise SystemExit(f'V++ compiler not found: {sys.argv[2]}')
    executable = Path(executable).resolve()
    root = Path(os.environ.get('VPP_HOME', executable.parent))
    if not (root / 'gói').is_dir() and (executable.parent.parent / 'share/vpp/gói').is_dir():
        root = executable.parent.parent / 'share/vpp'
    build = Path(os.environ.get('VPP_BUILD_DIR', root / 'build-pure-vpp'))
    inputs = {executable, *map(Path, sys.argv[3:])}
    for directory in (build / 'bin', executable.parent):
        inputs.update(directory / name for name in ('vpp', 'vpp-native', 'vpp-tools'))
    for directory in (build / 'native-vpp-runtime', root / 'native-vpp-runtime',
                      Path(os.environ['VPP_AOT_LINUX_OBJECT_DIR']) if os.environ.get('VPP_AOT_LINUX_OBJECT_DIR') else None):
        if directory is not None:
            inputs.update(directory.glob('*.o'))
    inputs.update((root / 'gói').rglob('*.vi'))
    options = {key: value for key, value in os.environ.items()
               if key.startswith('VPP_AOT_') or key in ('VPP_HOME', 'VPP_BUILD_DIR', 'VPP_NATIVE_ELF_LINK')}
    for key in ('VPP_AOT_VPP_OBJECT', 'VPP_AOT_PLATFORM_OBJECT', 'VPP_AOT_DYNAMIC_BRIDGE_OBJECT', 'VPP_AOT_ASSEMBLER'):
        if options.get(key):
            inputs.add(Path(options[key]))
    fingerprint = hashlib.sha256()
    fingerprint.update(json.dumps(options, sort_keys=True).encode())
    for path in sorted(inputs):
        if path.is_file():
            stat = path.stat()
            fingerprint.update(json.dumps([str(path.resolve()), stat.st_size, stat.st_mtime_ns]).encode())
    content = fingerprint.hexdigest() + '\n'
    if output.exists() and output.read_text() == content:
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=output.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
    try:
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
