#!/usr/bin/env python3
"""Guard GetReqKillOrCastCurrentCount MONSTER objective lookup."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]


def method(text, signature):
    start = text.index(signature)
    end = text.index("{", start) + 1
    depth = 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


player_cpp = (root / "src/server/game/Entities/Player/Player.cpp").read_text()
counter = method(player_cpp, "uint16 Player::GetReqKillOrCastCurrentCount(uint32 quest_id, int32 entry)")
assert "HasQuestObjectiveType(QUEST_OBJECTIVE_MONSTER)" in counter
assert "HasQuestObjectiveType(QUEST_OBJECTIVE_ITEM)" not in counter
assert "questObjective.Type == QUEST_OBJECTIVE_MONSTER" in counter

source = r'''
#include <cassert>
#include <cstdint>
#include <map>
#include <vector>

using uint16 = std::uint16_t;
using uint32 = std::uint32_t;
using int32 = std::int32_t;

enum QuestObjectiveType
{
    QUEST_OBJECTIVE_MONSTER = 0,
    QUEST_OBJECTIVE_ITEM = 1
};

struct QuestObjective
{
    uint32 ID = 0;
    int32 ObjectID = 0;
    QuestObjectiveType Type = QUEST_OBJECTIVE_MONSTER;
};

struct Quest
{
    bool used[2] = { false, false };
    std::vector<QuestObjective> Objectives;

    bool HasQuestObjectiveType(QuestObjectiveType type) const { return used[type]; }
};

struct ObjectMgr
{
    std::map<uint32, Quest> quests;

    Quest const* GetQuestTemplate(uint32 id) const
    {
        auto itr = quests.find(id);
        return itr == quests.end() ? nullptr : &itr->second;
    }
};

ObjectMgr objectMgr;
ObjectMgr* sObjectMgr = &objectMgr;

struct Player
{
    uint32 count = 0;

    uint16 GetQuestObjectiveCounter(uint32) const { return uint16(count); }
    uint16 GetReqKillOrCastCurrentCount(uint32 quest_id, int32 entry);
};
''' + "\n" + counter + r'''

int main()
{
    Quest monsterOnly;
    monsterOnly.used[QUEST_OBJECTIVE_MONSTER] = true;
    monsterOnly.Objectives.push_back({7, 1234, QUEST_OBJECTIVE_MONSTER});
    objectMgr.quests[100] = monsterOnly;

    Quest itemOnly;
    itemOnly.used[QUEST_OBJECTIVE_ITEM] = true;
    itemOnly.Objectives.push_back({8, 1234, QUEST_OBJECTIVE_ITEM});
    objectMgr.quests[101] = itemOnly;

    Quest mixed;
    mixed.used[QUEST_OBJECTIVE_MONSTER] = true;
    mixed.used[QUEST_OBJECTIVE_ITEM] = true;
    mixed.Objectives.push_back({9, 4321, QUEST_OBJECTIVE_ITEM});
    mixed.Objectives.push_back({10, 1234, QUEST_OBJECTIVE_MONSTER});
    objectMgr.quests[102] = mixed;

    Player player;
    player.count = 5;
    assert(player.GetReqKillOrCastCurrentCount(100, 1234) == 5); // monster-only quest must work
    assert(player.GetReqKillOrCastCurrentCount(100, 9999) == 0);
    assert(player.GetReqKillOrCastCurrentCount(101, 1234) == 0); // item objective is not a kill counter
    assert(player.GetReqKillOrCastCurrentCount(102, 1234) == 5);
    assert(player.GetReqKillOrCastCurrentCount(999, 1234) == 0);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-monster-objective-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: GetReqKillOrCastCurrentCount checks MONSTER objectives before lookup")
