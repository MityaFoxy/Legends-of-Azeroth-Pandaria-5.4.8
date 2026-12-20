#!/usr/bin/env python3
"""Destructive fixture test: only a disposable loa_plan_test_world_<digits> clone."""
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
    result = subprocess.run(client, input=sql, text=True, capture_output=True, timeout=90)
    if result.returncode:
        raise RuntimeError('mysql failed: ' + result.stderr.replace(os.environ.get('MYSQL_PWD', '\0'), '[redacted]'))
    return result.stdout

up = (root / 'sql/updates/world/2026_11_28_02_restore_timeless_healer.sql').read_text()
down = (root / 'contrib/diagnostics/world_quest_audit/rollback_timeless_healer.sql').read_text()
archive = 'timeless_healer_20261128_inserted_archive'
exists = query("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='" + archive + "'")
if exists.strip() != '0' and query('SELECT COUNT(*) FROM `' + archive + '`').strip() != '0':
    raise SystemExit('Archive is not empty; use a fresh disposable clone')
assert query('SELECT COUNT(*) FROM creature WHERE guid=5310650').strip() == '0'
count = query('SELECT COUNT(*) FROM creature')
# A GUID collision must never be deleted or overwritten.
query('INSERT INTO creature (guid,id,map) VALUES (5310650,67534,870)')
query(up)
assert query('SELECT id FROM creature WHERE guid=5310650').strip() == '67534'
assert query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '0'
query('DELETE FROM creature WHERE guid=5310650 AND id=67534')
# Another healer close to the cemetery blocks an otherwise free GUID.
assert query('SELECT COUNT(*) FROM creature WHERE guid=5310649').strip() == '0'
query('INSERT INTO creature (guid,id,map,position_x,position_y,position_z) VALUES (5310649,72676,870,-448,-5551,91)')
query(up)
assert query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '0'
assert query('SELECT COUNT(*) FROM creature WHERE guid=5310650').strip() == '0'
query('DELETE FROM creature WHERE guid=5310649 AND id=72676')
query(up)
row = query('SELECT * FROM creature WHERE guid=5310650')
assert row and query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '1'
query(up)
assert query('SELECT * FROM creature WHERE guid=5310650') == row
# Later customization must be preserved by rollback, leaving audit evidence.
query('UPDATE creature SET npcflag=64 WHERE guid=5310650')
query(down)
assert query('SELECT npcflag FROM creature WHERE guid=5310650').strip() == '64'
assert query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '1'
query('UPDATE creature SET npcflag=0 WHERE guid=5310650')
query(down)
assert not query('SELECT * FROM creature WHERE guid=5310650')
assert query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '0'
assert query('SELECT COUNT(*) FROM creature') == count
query(down)
assert query('SELECT COUNT(*) FROM creature') == count
print('PASS: collision, nearby healer, idempotence, drift preservation and exact rollback')
