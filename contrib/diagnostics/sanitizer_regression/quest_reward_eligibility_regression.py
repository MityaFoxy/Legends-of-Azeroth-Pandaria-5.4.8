#!/usr/bin/env python3
"""Exercise the actual packet reward branch with eligibility and inventory failures."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
source = (root / 'src/server/game/Handlers/QuestHandler.cpp').read_text()
handler = source.split('void WorldSession::HandleQuestgiverChooseRewardOpcode(', 1)[1].split(
    'void WorldSession::HandleQuestgiverRequestRewardOpcode(', 1)[0]
start = handler.index('    if (_player->CanRewardQuest(')
branch = handler[start:handler.rfind('\n}')]
program = r'''
#include <cassert>
struct Quest {}; struct Object {};
struct Packet { unsigned Reward = 0; unsigned Guid = 1; };
struct Menu { int offers = 0; void SendQuestGiverOfferReward(Quest const*, unsigned, bool) { ++offers; } };
struct Player {
    bool eligible = true, inventory = true;
    int rewards = 0;
    Menu menu; Menu* PlayerTalkClass = &menu;
    bool CanRewardQuest(Quest const*, bool) { return eligible; }
    bool CanRewardQuest(Quest const*, unsigned, bool) { return inventory; }
    void RewardQuest(Quest const*, unsigned, Object*) { ++rewards; }
};
void choose(Player* _player, Quest const* quest, Packet& packet, Object* object) { BRANCH }
int main() {
    Player player; Quest quest; Packet packet; Object object;
    player.eligible = false; // already rewarded, missing required items, or daily limit
    choose(&player, &quest, packet, &object);
    assert(player.rewards == 0 && player.menu.offers == 1);
    player.eligible = true; player.inventory = false; // no room for the reward
    choose(&player, &quest, packet, &object);
    assert(player.rewards == 0 && player.menu.offers == 2);
    player.inventory = true;
    choose(&player, &quest, packet, &object);
    assert(player.rewards == 1 && player.menu.offers == 2);
}
'''.replace('BRANCH', branch)
with tempfile.TemporaryDirectory(prefix='quest-reward-eligibility-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(program)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print('PASS: eligibility and inventory failures do not enter reward mutation')
