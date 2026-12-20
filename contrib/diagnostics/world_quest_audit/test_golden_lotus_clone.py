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

def execute(query):
    result = subprocess.run(client, input=query, text=True, capture_output=True, timeout=90)
    if result.returncode:
        # Avoid dumping the environment or credentials into test logs.
        raise RuntimeError('mysql failed: ' + result.stderr.replace(os.environ.get('MYSQL_PWD', '\0'), '[redacted]'))
    return result.stdout

migration = (root / 'sql/updates/world/2026_11_28_00_restore_golden_lotus_relations.sql').read_text()
rollback = (root / 'contrib/diagnostics/world_quest_audit/rollback_golden_lotus.sql').read_text()
archive = 'golden_lotus_20261128_inserted_archive'
exists = execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='" + archive + "'")
if exists.strip() != '0' and execute('SELECT COUNT(*) FROM `' + archive + '`').strip() != '0':
    raise SystemExit('Archive is not empty; use a fresh disposable clone')
# Seed representative customized rows; these remain in this disposable clone.
execute('INSERT IGNORE INTO creature_queststarter VALUES (58819,30191); '
        'INSERT IGNORE INTO creature_questender VALUES (58820,30195);')
query = ("SELECT 's',id,quest FROM creature_queststarter UNION ALL "
         "SELECT 'e',id,quest FROM creature_questender ORDER BY 1,2,3;")
before = execute(query)
execute(migration)
once = execute(query)
audit_query = 'SELECT kind,id,quest FROM `' + archive + '` ORDER BY kind,id,quest;'
audit = execute(audit_query)
assert len(audit.splitlines()) == 11, 'Expected fresh test clone with 11 missing target rows'
assert len(once.splitlines()) - len(before.splitlines()) == 11
execute(migration)
assert execute(query) == once and execute(audit_query) == audit
execute(rollback)
assert execute(query) == before
assert execute('SELECT COUNT(*) FROM `' + archive + '`').strip() == '0'
execute(rollback)
assert execute(query) == before
print('PASS: pre-existing rows preserved, additions audited, rerun stable, rollback exact and repeatable')
