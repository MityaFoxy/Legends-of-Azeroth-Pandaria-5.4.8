#!/usr/bin/env python3
"""Destructive engine test, restricted to a new empty disposable test schema."""
import os
from pathlib import Path
import re
import subprocess
import sys

name = sys.argv[1] if len(sys.argv) == 2 else ''
if not re.fullmatch(r'loa_plan_test_world_[0-9]+', name):
    raise SystemExit('Expected disposable database loa_plan_test_world_<digits>')
root = Path(__file__).resolve().parents[3]
client = ['mysql', '--connect-timeout=5', '-h', os.environ.get('LOA_TEST_DB_HOST', '127.0.0.1'),
          '-P', os.environ.get('LOA_TEST_DB_PORT', '3306'), '-u', os.environ['LOA_TEST_DB_USER'], '-N', '-B', name]

def query(sql):
    result = subprocess.run(client, input=sql, text=True, capture_output=True, timeout=90)
    if result.returncode:
        raise RuntimeError('mysql failed: ' + result.stderr.replace(os.environ.get('MYSQL_PWD', '\0'), '[redacted]'))
    return result.stdout.strip()

def expect_engine_error(sql):
    # Even permissive sql_mode must report failure, not silently mark an update applied.
    result = subprocess.run(client, input="SET SESSION sql_mode = '';\n" + sql,
                            text=True, capture_output=True, timeout=90)
    assert result.returncode != 0 and 'engine_ok' in result.stderr and 'null' in result.stderr.lower(), 'missing engine guard error'

def force_past_error(sql):
    result = subprocess.run([client[0], '--force', *client[1:]],
                            input="SET SESSION sql_mode = '';\n" + sql,
                            text=True, capture_output=True, timeout=90)
    assert 'engine_ok' in result.stderr and 'null' in result.stderr.lower(), 'expected engine guard error'

if query('SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()') != '0':
    raise SystemExit('Expected a new, empty disposable schema')
query('''
CREATE TABLE creature_template (entry INT PRIMARY KEY, npcflag BIGINT NOT NULL) ENGINE=InnoDB;
CREATE TABLE quest_template (ID INT PRIMARY KEY) ENGINE=InnoDB;
CREATE TABLE creature (id INT NOT NULL, map INT NOT NULL) ENGINE=InnoDB;
CREATE TABLE creature_queststarter (id INT NOT NULL, quest INT NOT NULL, PRIMARY KEY(id,quest)) ENGINE=MyISAM;
CREATE TABLE creature_questender (id INT NOT NULL, quest INT NOT NULL, PRIMARY KEY(id,quest)) ENGINE=InnoDB;
INSERT INTO creature_template VALUES (58819,2);
INSERT INTO quest_template VALUES (30191);
INSERT INTO creature VALUES (58819,870);
''')
up = (root / 'sql/updates/world/2026_11_28_00_restore_golden_lotus_relations.sql').read_text()
down = (root / 'contrib/diagnostics/world_quest_audit/rollback_golden_lotus.sql').read_text()
snapshot = ('SELECT (SELECT COUNT(*) FROM creature_queststarter),'
            '(SELECT COUNT(*) FROM creature_questender),'
            '(SELECT COUNT(*) FROM golden_lotus_20261128_inserted_archive)')
expect_engine_error(up)
assert query(snapshot) == '0\t0\t0', 'migration must not write when any target table is nontransactional'
force_past_error(up)
assert query(snapshot) == '0\t0\t0', 'continuing client must not apply migration writes'
query('ALTER TABLE creature_queststarter ENGINE=InnoDB')
query('ALTER TABLE golden_lotus_20261128_inserted_archive ENGINE=MyISAM')
expect_engine_error(up)
assert query(snapshot) == '0\t0\t0', 'unsafe audit table must also block migration'
query('ALTER TABLE golden_lotus_20261128_inserted_archive ENGINE=InnoDB')
assert query(up) == '1'
assert query(snapshot) == '1\t1\t2', 'verified transactional schema must still migrate'
query('ALTER TABLE creature_questender ENGINE=MyISAM')
expect_engine_error(down)
assert query(snapshot) == '1\t1\t2', 'rollback must preserve live rows and archive when engine is unsafe'
force_past_error(down)
assert query(snapshot) == '1\t1\t2', 'continuing client must not apply rollback writes'
query('ALTER TABLE creature_questender ENGINE=InnoDB')
query('ALTER TABLE golden_lotus_20261128_inserted_archive ENGINE=MyISAM')
expect_engine_error(down)
assert query(snapshot) == '1\t1\t2', 'unsafe audit table must also block rollback'
query('ALTER TABLE golden_lotus_20261128_inserted_archive ENGINE=InnoDB')
assert query(down) == '1'
assert query(snapshot) == '0\t0\t0', 'rollback must succeed after transactional engines are restored'
print('PASS: migration and rollback fail closed on nontransactional table; normal operation remains')
