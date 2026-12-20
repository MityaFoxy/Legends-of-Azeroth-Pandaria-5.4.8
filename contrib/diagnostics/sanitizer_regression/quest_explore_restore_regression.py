#!/usr/bin/env python3
"""Check that granting and restoring Explore credit set the same quest-log bit."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / 'src/server/game/Entities/Player'
source = (root / 'Player.cpp').read_text()
header = (root / 'Player.h').read_text()
slots = next(line for line in header.splitlines() if line.startswith('#define MAX_QUEST_COUNTS '))
helper = source[source.index('static void SetExploreObjectiveBit('):source.index('void Player::SendQuestUpdateAddCreditSimple(')]
grant = source.split('void Player::SendQuestUpdateAddCreditSimple(', 1)[1]
grant = grant[grant.index('if (logSlot < MAX_QUEST_LOG_SIZE)'):grant.index('\n}')]
restore = source.split('void Player::_LoadQuestObjectiveStatus(', 1)[1]
restore = restore.split('SetQuestSlotCounter(i, objective.StorageIndex, amount);', 1)[1].split('break;', 1)[0]

code = r'''
#include <cassert>
#include <cstdint>
#include <limits>
using int8 = std::int8_t;
using uint16 = std::uint16_t;
using uint32 = std::uint32_t;
SLOT_COUNT
enum { QUEST_OBJECTIVE_AREATRIGGER = 10, MAX_QUEST_LOG_SIZE = 25 };
struct Objective { int Type; int8 StorageIndex; };
struct Player {
    uint32 flags = 3;
    void SetQuestSlotState(uint16 slot, uint32 mask) { assert(slot == 5); flags |= mask; }
    void grant(uint16 logSlot, Objective const* objective);
    void restore(uint16 i, Objective const& objective, uint32 amount);
};
HELPER
void Player::grant(uint16 logSlot, Objective const* objective) { GRANT }
void Player::restore(uint16 i, Objective const& objective, uint32 amount) { RESTORE }
int main() {
    for (int i = 0; i < MAX_QUEST_COUNTS; ++i) {
        Objective objective{QUEST_OBJECTIVE_AREATRIGGER, static_cast<int8>(i)};
        Player live, loaded;
        live.grant(5, &objective);
        loaded.restore(5, objective, 1);
        loaded.restore(5, objective, 1);
        assert(live.flags == (3u | (0x100u << i)) && live.flags == loaded.flags);
    }
    for (int i : {-1, MAX_QUEST_COUNTS, 32, 127}) {
        Objective objective{QUEST_OBJECTIVE_AREATRIGGER, static_cast<int8>(i)};
        Player p;
        p.grant(5, &objective);
        p.restore(5, objective, 1);
        assert(p.flags == 3);
    }
    Objective objective{QUEST_OBJECTIVE_AREATRIGGER, 0};
    Player p;
    p.grant(MAX_QUEST_LOG_SIZE, &objective);
    p.restore(5, objective, 0);
    p.restore(5, {1, 0}, 3);
    assert(p.flags == 3);
}
'''.replace('SLOT_COUNT', slots).replace('HELPER', helper).replace('GRANT', grant).replace('RESTORE', restore)
code = '#include <initializer_list>\n' + code
with tempfile.TemporaryDirectory(prefix='quest-explore-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                    str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
