#!/usr/bin/env python3
"""Known-failing source guard: quest accept ScriptMgr hook should dispatch once.

Run with repository root argument. Exit 1 currently documents duplicate call sites;
this is not registered as a passing CTest until the behavior is fixed and tested.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
player = (root / 'src/server/game/Entities/Player/Player.cpp').read_text()
handler = (root / 'src/server/game/Handlers/QuestHandler.cpp').read_text()
add = player.split('void Player::AddQuest(Quest const* quest, Object* questGiver)', 1)[1].split('\nvoid Player::', 1)[0]
wrapper = player.split('void Player::AddQuestAndCheckCompletion(', 1)[1].split('\nvoid Player::AddQuest(', 1)[0]
packet = handler.split('void WorldSession::HandleQuestgiverAcceptQuestOpcode(', 1)[1].split('\nvoid WorldSession::', 1)[0]
assert 'AddQuest(quest, questGiver)' in wrapper
assert '_player->AddQuest(quest, object)' in packet
core = 'sScriptMgr->OnQuestAccept(this,' in add
bot_path = 'sScriptMgr->OnQuestAccept(this,' in wrapper
client_path = 'sScriptMgr->OnQuestAccept(_player,' in packet
if core and (bot_path or client_path):
    print(f'FAIL: ScriptMgr quest-accept dispatch appears both in AddQuest and in callers (wrapper={bot_path}, packet={client_path})', file=sys.stderr)
    raise SystemExit(1)
print('PASS: no duplicated ScriptMgr quest-accept sites detected')
