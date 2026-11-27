#!/usr/bin/env python3
"""Guard shared reward dispatch and document remaining legacy hooks."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
player = (root / 'src/server/game/Entities/Player/Player.cpp').read_text()
handler = (root / 'src/server/game/Handlers/QuestHandler.cpp').read_text()
reward = player.split('void Player::RewardQuest(', 1)[1].split('void Player::FailQuest(', 1)[0]
packet = handler.split('void WorldSession::HandleQuestgiverChooseRewardOpcode(', 1)[1].split('void WorldSession::HandleQuestgiverRequestRewardOpcode(', 1)[0]
assert packet.count('_player->RewardQuest(') == 1
assert packet.index('_player->CanRewardQuest(') < packet.index('_player->RewardQuest(')
assert '->AI()->OnQuestReward(' not in packet
assert reward.count('creatureQGiver->AI()->OnQuestReward(') == 1
assert reward.count('goQGiver->AI()->OnQuestReward(') == 1
assert reward.count('sScriptMgr->OnPlayerQuestRewarded(') == 1
assert reward.index('creatureQGiver->AI()->OnQuestReward(') < reward.index('sScriptMgr->OnPlayerQuestRewarded(')
assert reward.index('goQGiver->AI()->OnQuestReward(') < reward.index('sScriptMgr->OnPlayerQuestRewarded(')
print('PASS: packet and AI dispatch share Player::RewardQuest; legacy ScriptMgr/Eluna behavior requires separate verification')
