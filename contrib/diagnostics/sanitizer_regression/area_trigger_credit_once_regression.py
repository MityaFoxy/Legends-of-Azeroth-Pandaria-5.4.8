#!/usr/bin/env python3
"""Repeated entry must not add credit twice while other objectives remain."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
handler = (root / 'src/server/game/Handlers/MiscHandler.cpp').read_text().split('void WorldSession::HandleAreaTriggerOpcode(', 1)[1]
body = handler.split('for (const auto& objective : quest->Objectives)', 1)[1].split('if (quest->HasFlag', 1)[0]
player_cpp = (root / 'src/server/game/Entities/Player/Player.cpp').read_text()
grant = player_cpp.split('void Player::SendQuestUpdateAddCreditSimple(', 1)[1]
record = grant.split('{', 1)[1].split('WorldPacket data(', 1)[0]
program = r'''
#include <cassert>
#include <cstdint>
#include <unordered_map>
#include <vector>
using uint32 = std::uint32_t;
constexpr int QUEST_OBJECTIVE_AREATRIGGER = 10;
struct Objective { int Type; uint32 ID; };
struct Quest { std::vector<Objective> Objectives; uint32 GetQuestId() const { return 7; } };
struct Player { std::unordered_map<uint32,uint32> m_questObjectiveStatus; int saves=0, messages=0;
 uint32 GetQuestObjectiveCounter(uint32 id) const { auto it=m_questObjectiveStatus.find(id); return it==m_questObjectiveStatus.end() ? 0 : it->second; }
 void MarkQuestObjectiveToSave(uint32,uint32) { ++saves; }
 void SendQuestUpdateAddCreditSimple(Quest const* quest, Objective const* objective) { RECORD ++messages; }
};
void enter(Player* player, Quest const* quest, uint32 questId) {
 for (const auto& objective : quest->Objectives) BODY
}
int main() {
 Player player; Quest quest{{{10,42},{0,43}}};
 enter(&player,&quest,7); enter(&player,&quest,7);
 assert(player.GetQuestObjectiveCounter(42)==1 && player.saves==1 && player.messages==1);
}
'''.replace('BODY', body).replace('RECORD', record)
with tempfile.TemporaryDirectory(prefix='area-credit-once-') as directory:
    cpp=Path(directory)/'test.cpp'; binary=Path(directory)/'test'
    cpp.write_text(program)
    subprocess.run([sys.argv[2],'-std=c++20','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(cpp),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
