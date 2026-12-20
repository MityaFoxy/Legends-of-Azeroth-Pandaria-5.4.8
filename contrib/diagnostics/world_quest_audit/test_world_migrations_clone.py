#!/usr/bin/env python3
"""Apply/rollback the three migration candidates only on a disposable test clone."""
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
          '-P', os.environ.get('LOA_TEST_DB_PORT', '3306'), '-u', os.environ['LOA_TEST_DB_USER'],
          '-N', '-B', name]

def query(sql):
    result = subprocess.run(client, input=sql, text=True, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError('mysql failed: ' + result.stderr.replace(os.environ.get('MYSQL_PWD', '\0'), '[redacted]'))
    return result.stdout

world = root / 'sql/updates/world'
diag = root / 'contrib/diagnostics/world_quest_audit'
ups = [world / name for name in ('2026_11_28_00_restore_golden_lotus_relations.sql',
       '2026_11_28_01_restore_zino_quest_handoff.sql', '2026_11_28_02_restore_timeless_healer.sql')]
downs = [diag / name for name in ('rollback_golden_lotus.sql', 'rollback_zino.sql', 'rollback_timeless_healer.sql')]
for archive in ('golden_lotus_20261128_inserted_archive', 'zino_20261128_state_archive',
                'zino_20261128_links_archive', 'timeless_healer_20261128_inserted_archive'):
    exists = query("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='" + archive + "'")
    if exists.strip() != '0' and query('SELECT COUNT(*) FROM `' + archive + '`').strip() != '0':
        raise SystemExit('Archive is not empty; use a fresh disposable clone')
state = ("SELECT * FROM creature_template WHERE entry=67534; SELECT * FROM creature WHERE guid=520234; "
         "SELECT * FROM creature WHERE guid=5310650; SELECT COUNT(*) FROM creature; "
         "SELECT 's',id,quest FROM creature_queststarter UNION ALL "
         "SELECT 'e',id,quest FROM creature_questender ORDER BY 1,2,3;")
# Ensure repeatable pre-existing-row fixtures even on a fresh clone.
# These three seeded records remain in this disposable clone after the test.
query('INSERT IGNORE INTO creature_queststarter VALUES (58819,30191); '
      'INSERT IGNORE INTO creature_questender VALUES (58820,30195),(67534,32138);')
before = query(state)
for script in ups:
    query(script.read_text())
after = query(state)
assert after != before
assert query('SELECT COUNT(*) FROM golden_lotus_20261128_inserted_archive').strip() == '11'
assert query('SELECT COUNT(*) FROM zino_20261128_state_archive').strip() == '1'
assert query('SELECT COUNT(*) FROM zino_20261128_links_archive').strip() == '2'
assert query('SELECT COUNT(*) FROM timeless_healer_20261128_inserted_archive').strip() == '1'
for script in ups:
    query(script.read_text())
assert query(state) == after
assert len(query((diag / 'postflight.sql').read_text()).splitlines()) > 10
for script in reversed(downs):
    query(script.read_text())
assert query(state) == before
for script in reversed(downs):
    query(script.read_text())
assert query(state) == before
print('PASS: ordered migrations, repeat, postflight and reverse rollback')
