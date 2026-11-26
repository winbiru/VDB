"""Exercise the offline converter against disposable SQL catalogs."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
PAGE_SIZE = 4096


def run(args, success=True):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    assert (result.returncode == 0) == success, (args, result.stdout, result.stderr)
    return result


def check_pages(path, report):
    data = path.read_bytes()
    assert data[:8] == b'VDBPAGE1'
    major, minor, size, count, root, free = struct.unpack_from('<HHIIII', data, 8)
    assert (major, minor, size, free) == (1, 0, PAGE_SIZE, 0)
    assert len(data) == count * size and report['count'] == count
    assert 0 < root < count
    for page_id in range(count):
        page = bytearray(data[page_id * size:(page_id + 1) * size])
        offset = 36 if page_id == 0 else 24
        expected = struct.unpack_from('<I', page, offset)[0]
        struct.pack_into('<I', page, offset, 0)
        assert zlib.crc32(page) == expected, page_id
        if page_id:
            assert struct.unpack_from('<I', page)[0] == page_id
            assert page[4] in (1, 2, 5)
            if page[4] != 5:
                assert page[4] == (2 if page_id < root else 1)
    assert data[root * size + 4] == 1
    return data


def main():
    with tempfile.TemporaryDirectory(prefix='vdb-migration-test-') as directory:
        base = Path(directory)
        source = base / 'source.json'
        destination = base / 'snapshot.vdb'
        other = base / 'second.vdb'
        sql = base / 'fixture.sql'
        large = 'Việt Nam 🚀' * 400
        sql.write_text(f"""CREATE TABLE parent (id INT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE child (id INT PRIMARY KEY, pid INT, amount REAL, active BOOLEAN, note TEXT,
    FOREIGN KEY (pid) REFERENCES parent(id));
INSERT INTO parent VALUES (1,'Cà phê'), (2,'Trà');
INSERT INTO child VALUES (1,1,-2.25,TRUE,'{large}'), (2,2,NULL,FALSE,NULL);
CREATE UNIQUE INDEX ux_child ON child(pid,id);
CREATE VIEW live AS SELECT * FROM child;
CREATE VIEW live_again AS SELECT * FROM live;
CREATE DATABASE warehouse;
USE warehouse;
CREATE TABLE empty_table (id INT PRIMARY KEY);
CREATE TABLE stock (id INT PRIMARY KEY, name VARCHAR(40));
INSERT INTO stock VALUES (1,'Đà Lạt');
""", encoding='utf-8')
        run([ROOT / 'vdb', '--db', source, '-f', sql])
        original = source.read_bytes()

        def convert(src, dst, success=True, restore=False):
            args = [sys.executable, ROOT / 'distribution/migrate-binary.py']
            if restore:
                args.append('--restore')
            result = run([*args, src, dst], success)
            assert source.read_bytes() == original
            assert not list(base.glob('.vdb-migrate-*'))
            if success:
                return json.loads(result.stdout.splitlines()[-1])
            return result

        report = convert(source, destination)
        assert report['valid'] == 1 and report['tables'] == 4 and report['rows'] == 5, report
        assert report['items'] >= 20, report
        binary = check_pages(destination, report)
        assert destination.stat().st_mode & 0o777 == 0o600
        # The existing SQL and backup/restore paths must reject binary files
        # explicitly and must never modify them or publish a partial result.
        for args in ([ROOT / 'vdb', '--db', destination, '-e', 'SHOW DATABASES;'],
                     [ROOT / 'vdb', '--db', destination, '--backup', base / 'backup.vdb'],
                     [ROOT / 'vdb', '--db', base / 'restored.json', '--restore', destination]):
            result = run(args, False)
            assert 'snapshot binary v1.0' in result.stderr, result.stderr
            assert destination.read_bytes() == binary
        assert not (base / 'backup.vdb').exists()
        assert not (base / 'restored.json').exists()
        unknown = base / 'unknown.vdb'
        unknown.write_bytes(binary[:8] + b'\x02\x00' + binary[10:])
        result = run([ROOT / 'vdb', '--db', unknown, '-e', 'SHOW DATABASES;'], False)
        assert 'header snapshot binary' in result.stderr, result.stderr
        assert convert(source, other) == report
        assert other.read_bytes() == binary
        restored = base / 'restored.json'
        assert convert(destination, restored, restore=True) == report
        assert restored.stat().st_mode & 0o777 == 0o600
        assert destination.read_bytes() == binary
        original_catalog = json.loads(original)
        recovered_catalog = json.loads(restored.read_bytes())
        for before, after in zip(original_catalog['databases'], recovered_catalog['databases']):
            assert before['name'] == after['name']
            assert len(before['tables']) == len(after['tables'])
            for t1, t2 in zip(before['tables'], after['tables']):
                for key in ('name', 'columns', 'rows'):
                    assert t1[key] == t2[key], key
                for key in ('indexes', 'foreign_keys'):
                    assert t1.get(key, []) == t2.get(key, []), key
            assert before.get('views', []) == after.get('views', [])
        assert len(original_catalog['databases']) == len(recovered_catalog['databases'])
        for query in ('SELECT id, pid, amount, active FROM live_again ORDER BY id;',
                      'SHOW INDEXES FROM child;',
                      'USE warehouse; SELECT * FROM stock;'):
            before = run([ROOT / 'vdb', '--db', source, '-e', query])
            after = run([ROOT / 'vdb', '--db', restored, '-e', query])
            assert before.stdout == after.stdout, query
        roundtrip = base / 'roundtrip.vdb'
        assert convert(restored, roundtrip) == report
        assert roundtrip.read_bytes() == binary
        script = ROOT / 'distribution/migrate-binary.py'
        def snapshot_action(mode, src, dst=None, success=True):
            args = [sys.executable, script, mode, src]
            if dst is not None:
                args.append(dst)
            result = run(args, success)
            assert not list(base.glob('.vdb-migrate-*'))
            assert destination.read_bytes() == binary
            return json.loads(result.stdout.splitlines()[-1]) if success else result

        digest = hashlib.sha256(binary).hexdigest()
        verified = {**report, 'sha256': digest}
        assert snapshot_action('--verify', destination) == verified
        backup = base / 'backup.vdb'
        assert snapshot_action('--backup', destination, backup) == verified
        assert backup.read_bytes() == binary
        assert backup.stat().st_mode & 0o777 == 0o600
        recovered_binary = base / 'recovered.vdb'
        assert snapshot_action('--copy', backup, recovered_binary) == verified
        assert recovered_binary.read_bytes() == binary
        assert convert(recovered_binary, base / 'recovered.json', restore=True) == report
        snapshot_action('--backup', destination, backup, False)
        assert backup.read_bytes() == binary
        snapshot_action('--verify', destination, backup, False)
        snapshot_action('--copy', destination, success=False)
        lock = destination.with_name(destination.name + '.lock')
        lock.mkdir()
        snapshot_action('--verify', destination, success=False)
        assert lock.is_dir()
        lock.rmdir()
        restored_bytes = restored.read_bytes()
        convert(destination, restored, False, restore=True)
        assert restored.read_bytes() == restored_bytes

        # Reseal maliciously altered pages to exercise structural validation
        # independently of the checksum check.
        def reseal(data, page_id):
            start = page_id * PAGE_SIZE
            offset = start + (36 if page_id == 0 else 24)
            struct.pack_into('<I', data, offset, 0)
            struct.pack_into('<I', data, offset, zlib.crc32(data[start:start + PAGE_SIZE]))

        def reject(data):
            corrupt = base / 'corrupt.vdb'
            corrupt.write_bytes(data)
            failed_restore = base / 'failed-restore.json'
            convert(corrupt, failed_restore, False, restore=True)
            assert not failed_restore.exists()
            snapshot_action('--verify', corrupt, success=False)
            failed_copy = base / 'failed-copy.vdb'
            snapshot_action('--copy', corrupt, failed_copy, False)
            assert not failed_copy.exists()
            assert corrupt.read_bytes() == data
            assert destination.read_bytes() == binary

        reject(binary[:-1])
        damaged = bytearray(binary)
        damaged[PAGE_SIZE + 100] ^= 1
        reject(damaged)
        damaged = bytearray(binary)
        struct.pack_into('<H', damaged, 8, 2)
        reseal(damaged, 0)
        reject(damaged)
        # Page 1 belongs to the first heap, and its successor cannot jump
        # into the second heap even if both are valid heap pages.
        damaged = bytearray(binary)
        struct.pack_into('<I', damaged, PAGE_SIZE + 12, 2)
        reseal(damaged, 1)
        reject(damaged)
        # Append a correctly checksummed but unreachable catalog page.
        damaged = bytearray(binary)
        count = report['count']
        damaged.extend(binary[-PAGE_SIZE:])
        struct.pack_into('<I', damaged, 16, count + 1)
        struct.pack_into('<I', damaged, count * PAGE_SIZE, count)
        reseal(damaged, 0)
        reseal(damaged, count)
        reject(damaged)
        # Snapshot headers and pages must have zero LSN and no free chain.
        damaged = bytearray(binary)
        damaged[28] = 1
        reseal(damaged, 0)
        reject(damaged)
        overflow = next(i for i in range(1, count) if binary[i * PAGE_SIZE + 4] == 5)
        damaged = bytearray(binary)
        struct.pack_into('<I', damaged, overflow * PAGE_SIZE + 12, 0)
        reseal(damaged, overflow)
        reject(damaged)
        convert(source, destination, False)
        assert destination.read_bytes() == binary
        convert(source, source, False)
        folder = base / 'folder'
        folder.mkdir()
        convert(source, folder, False)
        link = base / 'link.vdb'
        link.symlink_to(base / 'missing')
        convert(source, link, False)
        assert link.is_symlink()
        failed = base / 'failed.vdb'
        for path in (source, failed):
            lock = path.with_name(path.name + '.lock')
            lock.mkdir()
            convert(source, failed, False)
            assert lock.is_dir() and not failed.exists()
            lock.rmdir()
        invalid = base / 'invalid.json'
        catalog = json.loads(original)
        child = next(t for d in catalog['databases'] for t in d['tables'] if t['name'] == 'CHILD')
        child['rows'][0][1] = 999
        invalid.write_text(json.dumps(catalog, ensure_ascii=False), encoding='utf-8')
        convert(invalid, failed, False)
        assert not failed.exists()
        assert not list(base.glob('*.lock'))
        # Reject aliases to an existing source as well as malformed JSON.
        alias = base / 'alias.json'
        os.link(source, alias)
        convert(source, failed, False)
        alias.unlink()
        invalid.write_text('{broken', encoding='utf-8')
        convert(invalid, failed, False)
        assert not failed.exists() and not list(base.glob('*.lock'))
    print('VDB binary migration: PASS')


if __name__ == '__main__':
    main()
