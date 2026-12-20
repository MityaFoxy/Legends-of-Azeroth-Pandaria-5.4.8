#!/usr/bin/env python3
"""Destructive Zino migration test: only a disposable loa_plan_test_world_<digits> clone."""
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

up = (root / 'sql/updates/world/2026_11_28_01_restore_zino_quest_handoff.sql').read_text()
down = (root / 'contrib/diagnostics/world_quest_audit/rollback_zino.sql').read_text()
for archive in ('zino_20261128_state_archive', 'zino_20261128_links_archive'):
    exists = query("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='" + archive + "'")
    if exists.strip() != '0' and query('SELECT COUNT(*) FROM `' + archive + '`').strip() != '0':
        raise SystemExit('Archive is not empty; use a fresh disposable clone')
state = ('SELECT faction,npcflag,unit_flags FROM creature_template WHERE entry=67534; '
         'SELECT guid,id,map,phaseMask,phaseId,phaseGroup FROM creature WHERE guid=520234;')
links = ("SELECT 's',id,quest FROM creature_queststarter UNION ALL "
         "SELECT 'e',id,quest FROM creature_questender ORDER BY 1,2,3;")
assert query(state) == '14\t0\t0\n520234\t67534\t870\t1\t0\t0\n', 'Expected verified fixture state'
# Representative pre-existing relation, deliberately kept in this disposable DB.
query('INSERT IGNORE INTO creature_questender VALUES (67534,32138);')
before, oldlinks = query(state), query(links)
query(up)
first, newlinks = query(state), query(links)
assert first == '83\t2\t33536\n520234\t67534\t870\t4\t0\t0\n'
assert len(newlinks.splitlines()) - len(oldlinks.splitlines()) == 2
assert query('SELECT COUNT(*) FROM zino_20261128_links_archive;').strip() == '2'
query(up)
assert query(state) == first and query(links) == newlinks
query(down)
assert query(state) == before and query(links) == oldlinks
assert query('SELECT COUNT(*) FROM zino_20261128_state_archive;').strip() == '0'
query(down)
assert query(state) == before and query(links) == oldlinks
# User customization prior to migration must block the entire adaptation.
query('UPDATE creature_template SET unit_flags=64 WHERE entry=67534;')
custom = query(state)
query(up)
assert query(state) == custom and query(links) == oldlinks
assert query('SELECT COUNT(*) FROM zino_20261128_state_archive;').strip() == '0'
query('UPDATE creature_template SET unit_flags=0 WHERE entry=67534;')
# If an operator changes a migrated value later, rollback must not overwrite it.
query(up)
query('UPDATE creature_template SET npcflag=66 WHERE entry=67534;')
query(down)
assert query('SELECT npcflag FROM creature_template WHERE entry=67534;').strip() == '66'
assert query('SELECT COUNT(*) FROM zino_20261128_state_archive;').strip() == '1'
query('UPDATE creature_template SET npcflag=2 WHERE entry=67534;')
query(down)
assert query(state) == before and query(links) == oldlinks
assert query('SELECT COUNT(*) FROM zino_20261128_state_archive;').strip() == '0'
print('PASS: pre-existing link, idempotence, rollback, custom-state skip and drift preservation')
