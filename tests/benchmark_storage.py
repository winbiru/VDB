"""Reproducible CLI/catalog baseline. Runs only against temporary catalogs."""
import argparse
import json
import math
import platform
from pathlib import Path
import resource
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def measure(command):
    start = time.perf_counter()
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
    elapsed = time.perf_counter() - start
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {'seconds': elapsed, 'max_child_rss_bytes': usage.ru_maxrss * (1 if sys.platform == 'darwin' else 1024),
            'input_blocks': usage.ru_inblock, 'output_blocks': usage.ru_oublock,
            'results': [json.loads(line) for line in run.stdout.splitlines()]}


def sample(command):
    # Fresh process per sample so resource counters refer only to this command.
    return json.loads(subprocess.check_output([sys.executable, __file__, '--measure', *map(str, command)], text=True))


def summarize(samples):
    times = sorted(item['seconds'] for item in samples)
    def percentile(p):
        return times[max(0, math.ceil(p * len(times)) - 1)] * 1000
    return {'samples': len(times), 'p50_ms': statistics.median(times) * 1000,
            'p95_ms': percentile(.95), 'p99_ms': percentile(.99),
            'operations_per_second': len(times) / sum(times),
            'max_child_rss_bytes': max(item['max_child_rss_bytes'] for item in samples),
            'input_blocks': sum(item['input_blocks'] for item in samples),
            'output_blocks': sum(item['output_blocks'] for item in samples)}


def benchmark(rows, repeats):
    with tempfile.TemporaryDirectory(prefix='vdb-benchmark-') as directory:
        db = Path(directory) / 'catalog.json'
        sql = Path(directory) / 'load.sql'
        with sql.open('w') as output:
            output.write('CREATE TABLE sample (id INT, label TEXT, amount REAL);\n')
            for start in range(0, rows, 1000):
                values = ','.join(f"({i},'row-{i}',{i % 100}.25)" for i in range(start, min(start+1000, rows)))
                output.write(f'INSERT INTO sample VALUES {values};\n')
        cli = [ROOT / 'vdb', '--db', db]
        load = sample([*cli, '--new', '-f', sql])
        load.pop('results')
        load['rows_per_second'] = rows / load['seconds']
        point = rows // 2
        workloads = {
            'scan_count': ('SELECT COUNT(*) FROM sample;', [[rows]]),
            'point_scan': (f'SELECT id FROM sample WHERE id={point};', [[point]]),
            'range_scan': (f'SELECT id FROM sample WHERE id BETWEEN {point} AND {min(rows-1, point+9)} ORDER BY id;', [[i] for i in range(point, min(rows, point+10))]),
            'update': (f'UPDATE sample SET amount=123.25 WHERE id={point};', None),
        }
        results = {}
        for name, (query, expected) in workloads.items():
            samples = [sample([*cli, '--existing', '-e', query]) for _ in range(repeats)]
            if expected is not None:
                assert all(item['results'][-1]['rows'] == expected for item in samples), name
            else:
                assert all(item['results'][-1]['affected_rows'] == 1 for item in samples), name
            results[name] = summarize(samples)
        assert sample([*cli, '--existing', '-e', f'SELECT amount FROM sample WHERE id={point};'])['results'][-1]['rows'] == [[123.25]]
        return {'rows': rows, 'catalog_bytes': db.stat().st_size, 'load': load, 'workloads': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rows', type=int, nargs='+', default=[1000])
    parser.add_argument('--repeats', type=int, default=10)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if min(args.rows) < 1 or args.repeats < 1:
        parser.error('rows and repeats must be positive')
    compiler = os.environ.get('VPP') or shutil.which('vpp') or str(Path.home() / 'V++/VPP')
    compiler_path = Path(compiler).resolve()
    def optional_command(command, cwd=None):
        run = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
        return run.stdout.strip() if run.returncode == 0 else None
    hardware = {'processor': platform.processor(), 'logical_cpus': os.cpu_count()}
    if sys.platform == 'darwin':
        hardware['model'] = optional_command(['sysctl', '-n', 'machdep.cpu.brand_string'])
        hardware['ram_bytes'] = int(optional_command(['sysctl', '-n', 'hw.memsize']) or 0)
    elif sys.platform.startswith('linux'):
        hardware['ram_bytes'] = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    report = {'platform': platform.platform(), 'architecture': platform.machine(),
              'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'dirty_tree': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT)),
              'vpp_pin': (ROOT / 'distribution/VPP_REVISION').read_text().strip(),
              'compiler_path': str(compiler_path),
              'compiler_checkout': optional_command(['git', '-C', str(compiler_path.parent), 'rev-parse', 'HEAD']),
              'hardware': hardware,
              'vdb_version': (ROOT / 'VERSION').read_text().strip(),
              'configuration': 'JSON catalog, serial CLI, no index; child RSS and OS block I/O counters',
              'datasets': [benchmark(rows, args.repeats) for rows in args.rows]}
    output = json.dumps(report, indent=2) + '\n'
    if args.output:
        args.output.write_text(output)
    print(output, end='')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--measure']:
        print(json.dumps(measure(sys.argv[2:])))
    else:
        main()
