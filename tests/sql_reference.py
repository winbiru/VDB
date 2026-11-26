"""Compare the shared SQL subset against SQLite, with explicit ordering."""
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix='vdb-reference-') as directory:
        catalog = Path(directory) / 'catalog.json'
        with sqlite3.connect(':memory:') as reference:
            reference.execute('PRAGMA foreign_keys=ON')

            def vdb(sql, success=True):
                result = subprocess.run([ROOT / 'vdb', '--db', catalog, '-e', sql],
                                        capture_output=True, text=True, check=False)
                if success:
                    assert result.returncode == 0, (sql, result.stderr)
                    return [json.loads(line) for line in result.stdout.splitlines()]
                assert result.returncode != 0, sql

            def execute(sql):
                reference.executescript(sql)
                vdb(sql)

            def compare(sql):
                expected = [list(row) for row in reference.execute(sql)]
                actual = vdb(sql)[-1]['rows']
                assert actual == expected, (sql, actual, expected)

            def reject(sql):
                before = catalog.read_bytes()
                try:
                    reference.execute(sql)
                except sqlite3.Error:
                    reference.rollback()
                else:
                    raise AssertionError(f'Reference accepted {sql}')
                vdb(sql, success=False)
                assert catalog.read_bytes() == before, sql

            execute("""CREATE TABLE parent (id INT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
                CREATE TABLE child (id INT PRIMARY KEY, pid INT, amount REAL,
                    note TEXT, FOREIGN KEY (pid) REFERENCES parent(id));
                INSERT INTO parent VALUES (1, 'Cà phê'), (2, 'Trà'), (3, 'O''Brien 🚀');
                INSERT INTO child VALUES (1,1,7.5,NULL), (2,1,-2.25,'a'),
                    (3,2,NULL,'b'), (4,NULL,0,NULL);""")
            queries = [
                'SELECT id, name FROM parent ORDER BY id;',
                'SELECT id FROM child WHERE amount = NULL ORDER BY id;',
                'SELECT id FROM child WHERE amount IS NULL ORDER BY id;',
                'SELECT id FROM child WHERE pid NOT IN (1,NULL) ORDER BY id;',
                'SELECT COUNT(*), COUNT(amount), SUM(amount), AVG(amount), MIN(amount), MAX(amount) FROM child;',
                'SELECT p.id, c.id FROM parent AS p LEFT JOIN child AS c ON p.id=c.pid ORDER BY p.id,c.id;',
                'SELECT pid, COUNT(*) AS n FROM child GROUP BY pid ORDER BY pid;',
                'SELECT DISTINCT note FROM child ORDER BY note;',
                'SELECT id FROM child WHERE amount BETWEEN -3 AND 8 ORDER BY id DESC LIMIT 2 OFFSET 1;',
                'SELECT id FROM child WHERE amount < 0 OR pid = 2 AND note IS NOT NULL ORDER BY id;',
            ]
            for sql in queries:
                compare(sql)
            execute('CREATE INDEX child_pid ON child(pid);')
            for sql in queries:
                compare(sql)
            reject("INSERT INTO parent VALUES (1,'duplicate');")
            reject('INSERT INTO parent VALUES (4,NULL);')
            reject("INSERT INTO parent VALUES (4,'Trà');")
            reject('INSERT INTO child VALUES (5,999,1,NULL);')
            reject('DELETE FROM parent WHERE id=1;')
            execute('BEGIN; UPDATE child SET amount=99 WHERE id=1; ROLLBACK;')
            compare('SELECT id,amount FROM child ORDER BY id;')
            execute('BEGIN; UPDATE child SET amount=99 WHERE id=1; COMMIT;')
            compare('SELECT id,amount FROM child ORDER BY id;')
    print('SQLite reference SQL: PASS')


if __name__ == '__main__':
    main()
