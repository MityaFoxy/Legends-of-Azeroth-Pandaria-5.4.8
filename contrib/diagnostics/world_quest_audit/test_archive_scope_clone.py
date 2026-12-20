#!/usr/bin/env python3
"""Verify unrelated archive rows stay untouched; use only disposable test clone."""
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
    return result.stdout

world = root / 'sql/updates/world'
diag = root / 'contrib/diagnostics/world_quest_audit'
for archive in ('golden_lotus_20261128_inserted_archive', 'zino_20261128_state_archive', 'zino_20261128_links_archive'):
    assert query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '0', 'Use a clone with empty migration archives'
assert query('SELECT COUNT(*) FROM creature_queststarter WHERE id=67535 AND quest=32138').strip() == '1'
assert query('SELECT faction,npcflag,unit_flags FROM creature_template WHERE entry=67535').strip() == '83\t2\t0'
# Make a different template resemble the post-migration state, then add decoy archive records.
query("UPDATE creature_template SET unit_flags=33536 WHERE entry=67535; "
      "INSERT INTO golden_lotus_20261128_inserted_archive (kind,id,quest) VALUES ('starter',67535,32138); "
      "INSERT INTO zino_20261128_links_archive (kind,id,quest) VALUES ('starter',67535,32138); "
      "INSERT INTO zino_20261128_state_archive (entry,guid,faction,npcflag,unit_flags,phaseMask,phaseId,phaseGroup) "
      "VALUES (67535,580407,14,0,0,1,0,0);")
state = query('SELECT faction,npcflag,unit_flags FROM creature_template WHERE entry=67535; SELECT phaseMask FROM creature WHERE guid=580407;')
for filename in ('2026_11_28_00_restore_golden_lotus_relations.sql', '2026_11_28_01_restore_zino_quest_handoff.sql'):
    query((world / filename).read_text())
for filename in ('rollback_zino.sql', 'rollback_golden_lotus.sql'):
    query((diag / filename).read_text())
assert query('SELECT faction,npcflag,unit_flags FROM creature_template WHERE entry=67535; SELECT phaseMask FROM creature WHERE guid=580407;') == state
assert query('SELECT COUNT(*) FROM creature_queststarter WHERE id=67535 AND quest=32138').strip() == '1'
for archive in ('golden_lotus_20261128_inserted_archive', 'zino_20261128_state_archive', 'zino_20261128_links_archive'):
    assert query('SELECT COUNT(*) FROM `' + archive + '`').strip() == '1', archive
# Remove exactly the decoy records and restore the test-only template edit.
query("DELETE FROM golden_lotus_20261128_inserted_archive WHERE kind='starter' AND id=67535 AND quest=32138; "
      "DELETE FROM zino_20261128_links_archive WHERE kind='starter' AND id=67535 AND quest=32138; "
      "DELETE FROM zino_20261128_state_archive WHERE entry=67535 AND guid=580407; "
      "UPDATE creature_template SET unit_flags=0 WHERE entry=67535 AND unit_flags=33536;")
print('PASS: unrelated archive rows and live data were untouched')
