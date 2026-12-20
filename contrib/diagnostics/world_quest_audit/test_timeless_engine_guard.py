#!/usr/bin/env python3
"""Destructive engine test, using a new empty schema and a disposable source clone."""
import os
from pathlib import Path
import re
import subprocess
import sys

if len(sys.argv) != 3 or not all(re.fullmatch(r'loa_plan_test_world_[0-9]+', x) for x in sys.argv[1:]) or sys.argv[1] == sys.argv[2]:
    raise SystemExit('Expected different disposable test target and source schemas')
name, source = sys.argv[1:]
root = Path(__file__).resolve().parents[3]
client = ['mysql', '--connect-timeout=5', '-h', os.environ.get('LOA_TEST_DB_HOST', '127.0.0.1'),
          '-P', os.environ.get('LOA_TEST_DB_PORT', '3306'), '-u', os.environ['LOA_TEST_DB_USER'], '-N', '-B', name]

def execute(sql, expect_error=False, force=False):
    args = [client[0], '--force', *client[1:]] if force else client
    result = subprocess.run(args, input="SET SESSION sql_mode = '';\n" + sql,
                            text=True, capture_output=True, timeout=90)
    if expect_error:
        assert (result.returncode != 0 or force) and 'engine_ok' in result.stderr and 'null' in result.stderr.lower(), 'missing engine guard error'
    elif result.returncode:
        raise RuntimeError('mysql failed: ' + result.stderr.replace(os.environ.get('MYSQL_PWD', '\0'), '[redacted]'))
    return result.stdout.strip()

if execute('SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()') != '0':
    raise SystemExit('Expected a new, empty disposable target schema')
execute(f'''
CREATE TABLE creature LIKE `{source}`.creature;
CREATE TABLE creature_template LIKE `{source}`.creature_template;
CREATE TABLE game_graveyard_zone LIKE `{source}`.game_graveyard_zone;
INSERT INTO creature_template SELECT * FROM `{source}`.creature_template WHERE entry=72676;
INSERT INTO game_graveyard_zone SELECT * FROM `{source}`.game_graveyard_zone WHERE id=4635 AND ghost_zone=6757;
ALTER TABLE creature ENGINE=MyISAM;
''')
up = (root / 'sql/updates/world/2026_11_28_02_restore_timeless_healer.sql').read_text()
down = (root / 'contrib/diagnostics/world_quest_audit/rollback_timeless_healer.sql').read_text()
snapshot = '''SELECT (SELECT COUNT(*) FROM creature WHERE guid=5310650),
 (SELECT COUNT(*) FROM timeless_healer_20261128_inserted_archive WHERE guid=5310650)'''
execute(up, expect_error=True)
assert execute(snapshot) == '0\t0'
execute(up, expect_error=True, force=True)
assert execute(snapshot) == '0\t0'
execute('ALTER TABLE creature ENGINE=InnoDB; ALTER TABLE timeless_healer_20261128_inserted_archive ENGINE=InnoDB')
execute(up)
assert execute(snapshot) == '1\t1'
execute('ALTER TABLE creature ADD COLUMN extra_test INT NULL')
execute(up, expect_error=True, force=True)
execute(down, expect_error=True, force=True)
assert execute(snapshot) == '1\t1', 'incompatible creature schema must preserve live row and archive'
execute('ALTER TABLE creature DROP COLUMN extra_test')
execute('ALTER TABLE timeless_healer_20261128_inserted_archive ENGINE=MyISAM')
execute(down, expect_error=True, force=True)
assert execute(snapshot) == '1\t1', 'unsafe engine must preserve live row and archive'
execute('DELETE FROM creature WHERE guid=5310650')
execute(down, expect_error=True, force=True)
assert execute(snapshot) == '0\t1', 'unsafe engine must preserve orphaned archive for review'
execute('ALTER TABLE timeless_healer_20261128_inserted_archive ENGINE=InnoDB')
execute(down)
assert execute(snapshot) == '0\t0'
print('PASS: unsafe Timeless engine blocks migration, rollback and archive cleanup')
