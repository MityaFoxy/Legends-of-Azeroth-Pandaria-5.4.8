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

def execute(sql, expect_error=False):
    result = subprocess.run(client, input="SET SESSION sql_mode = '';\n" + sql,
                            text=True, capture_output=True, timeout=90)
    if expect_error:
        assert result.returncode != 0 and 'engine_ok' in result.stderr and 'null' in result.stderr.lower(), 'missing engine guard error'
    elif result.returncode:
        raise RuntimeError('mysql failed: ' + result.stderr.replace(os.environ.get('MYSQL_PWD', '\0'), '[redacted]'))
    return result.stdout.strip()

def force_past_error(sql):
    result = subprocess.run([client[0], '--force', *client[1:]],
                            input="SET SESSION sql_mode = '';\n" + sql,
                            text=True, capture_output=True, timeout=90)
    assert 'engine_ok' in result.stderr and 'null' in result.stderr.lower(), 'expected engine guard error'

if execute('SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()') != '0':
    raise SystemExit('Expected a new, empty disposable schema')
execute('''
CREATE TABLE creature_template (entry INT PRIMARY KEY, faction INT NOT NULL, npcflag BIGINT NOT NULL, unit_flags INT NOT NULL) ENGINE=InnoDB;
CREATE TABLE creature (guid INT PRIMARY KEY, id INT NOT NULL, map INT NOT NULL, phaseMask INT NOT NULL, phaseId INT NOT NULL, phaseGroup INT NOT NULL) ENGINE=InnoDB;
CREATE TABLE quest_template (ID INT PRIMARY KEY) ENGINE=InnoDB;
CREATE TABLE quest_template_addon (ID INT PRIMARY KEY, NextQuestID INT NOT NULL, PrevQuestID INT NOT NULL) ENGINE=InnoDB;
CREATE TABLE creature_queststarter (id INT NOT NULL, quest INT NOT NULL, PRIMARY KEY(id,quest)) ENGINE=MyISAM;
CREATE TABLE creature_questender (id INT NOT NULL, quest INT NOT NULL, PRIMARY KEY(id,quest)) ENGINE=InnoDB;
CREATE TABLE game_event_creature (guid INT NOT NULL) ENGINE=InnoDB;
CREATE TABLE pool_creature (guid INT NOT NULL) ENGINE=InnoDB;
INSERT INTO creature_template VALUES (67534,14,0,0);
INSERT INTO creature VALUES (520234,67534,870,1,0,0),(520235,67535,870,4,0,0);
INSERT INTO quest_template VALUES (32138),(32139);
INSERT INTO quest_template_addon VALUES (32138,32139,0),(32139,0,32138);
INSERT INTO creature_queststarter VALUES (67535,32138);
''')
up = (root / 'sql/updates/world/2026_11_28_01_restore_zino_quest_handoff.sql').read_text()
down = (root / 'contrib/diagnostics/world_quest_audit/rollback_zino.sql').read_text()
snapshot = '''SELECT (SELECT faction FROM creature_template WHERE entry=67534),
 (SELECT npcflag FROM creature_template WHERE entry=67534),
 (SELECT unit_flags FROM creature_template WHERE entry=67534),
 (SELECT phaseMask FROM creature WHERE guid=520234),
 (SELECT COUNT(*) FROM creature_queststarter WHERE id=67534),
 (SELECT COUNT(*) FROM creature_questender WHERE id=67534),
 (SELECT COUNT(*) FROM zino_20261128_state_archive),
 (SELECT COUNT(*) FROM zino_20261128_links_archive)'''
execute(up, expect_error=True)
assert execute(snapshot) == '14\t0\t0\t1\t0\t0\t0\t0'
force_past_error(up)
assert execute(snapshot) == '14\t0\t0\t1\t0\t0\t0\t0', 'continuing client must not apply migration writes'
execute('ALTER TABLE creature_queststarter ENGINE=InnoDB')
tables = ('creature_template', 'creature', 'creature_queststarter', 'creature_questender',
          'zino_20261128_state_archive', 'zino_20261128_links_archive')
for table in tables:
    execute(f'ALTER TABLE `{table}` ENGINE=MyISAM')
    execute(up, expect_error=True)
    assert execute(snapshot) == '14\t0\t0\t1\t0\t0\t0\t0', table
    execute(f'ALTER TABLE `{table}` ENGINE=InnoDB')
execute(up)
assert execute(snapshot) == '83\t2\t33536\t4\t1\t2\t1\t3'
for index, table in enumerate(tables):
    execute(f'ALTER TABLE `{table}` ENGINE=MyISAM')
    execute(down, expect_error=True)
    assert execute(snapshot) == '83\t2\t33536\t4\t1\t2\t1\t3', table
    if index == 0:
        force_past_error(down)
        assert execute(snapshot) == '83\t2\t33536\t4\t1\t2\t1\t3', 'continuing client must not apply rollback writes'
    execute(f'ALTER TABLE `{table}` ENGINE=InnoDB')
execute(down)
assert execute(snapshot) == '14\t0\t0\t1\t0\t0\t0\t0'
print('PASS: six table engines guarded for Zino migration and rollback')
