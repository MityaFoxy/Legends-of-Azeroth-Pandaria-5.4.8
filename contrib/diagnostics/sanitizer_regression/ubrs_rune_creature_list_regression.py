#!/usr/bin/env python3
"""Guard UBRS Dragonspire rune creature storage against fixed-array overflow."""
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


script = (root / "src/server/scripts/EasternKingdoms/BlackrockMountain/BlackrockSpire/instance_blackrock_spire.cpp").read_text()
assert "ObjectGuid runecreaturelist[7][5]" not in script
assert "std::vector<ObjectGuid> runecreaturelist[7]" in script
assert "creaturecount" not in script
store = method(script, "void Dragonspireroomstore()")
check = method(script, "void Dragonspireroomcheck()")
assert "runecreaturelist[i].clear()" in store
assert "runecreaturelist[i].push_back(" in store
assert "runecreaturelist[i][ii]" not in check
assert "for (ObjectGuid const& guid : runecreaturelist[i])" in check

source = r'''
#include <cassert>
#include <cstdint>
#include <list>
#include <map>
#include <utility>
#include <vector>

using uint8 = std::uint8_t;
using uint32 = std::uint32_t;

struct ObjectGuid
{
    uint32 value = 0;
    ObjectGuid() = default;
    ObjectGuid(uint32 v) : value(v) { }
    static ObjectGuid const Empty;
    bool operator<(ObjectGuid const& other) const { return value < other.value; }
    bool operator==(ObjectGuid const& other) const { return value == other.value; }
};
ObjectGuid const ObjectGuid::Empty{0};

enum
{
    GO_STATE_ACTIVE = 0,
    GO_STATE_READY = 1,
    GO_HALL_RUNE_1 = 1001,
    GO_HALL_RUNE_2,
    GO_HALL_RUNE_3,
    GO_HALL_RUNE_4,
    GO_HALL_RUNE_5,
    GO_HALL_RUNE_6,
    GO_HALL_RUNE_7,
    DATA_HALL_RUNE_1 = 16,
    DATA_HALL_RUNE_2,
    DATA_HALL_RUNE_3,
    DATA_HALL_RUNE_4,
    DATA_HALL_RUNE_5,
    DATA_HALL_RUNE_6,
    DATA_HALL_RUNE_7,
    DATA_DRAGONSPIRE_ROOM = 30,
    DONE = 4
};

uint32 const DragonspireMobs[3] = { 2001, 2002, 2003 };

struct GameObject
{
    uint32 entry = 0;
    int state = GO_STATE_ACTIVE;
    uint32 GetEntry() const { return entry; }
    int GetGoState() const { return state; }
};

struct Creature
{
    ObjectGuid guid;
    bool alive = true;
    ObjectGuid GetGUID() const { return guid; }
    bool IsAlive() const { return alive; }
};

struct Instance
{
    std::map<ObjectGuid, GameObject*> gameObjects;
    std::map<ObjectGuid, Creature*> creatures;

    GameObject* GetGameObject(ObjectGuid guid)
    {
        auto itr = gameObjects.find(guid);
        return itr == gameObjects.end() ? nullptr : itr->second;
    }

    Creature* GetCreature(ObjectGuid guid)
    {
        auto itr = creatures.find(guid);
        return itr == creatures.end() ? nullptr : itr->second;
    }
};

std::map<std::pair<ObjectGuid, uint32>, std::vector<Creature*>> roomCreatures;

void GetCreatureListWithEntryInGrid(std::list<Creature*>& out, GameObject* rune, uint32 entry, float)
{
    auto itr = roomCreatures.find({ ObjectGuid(uint32(rune->entry)), entry });
    if (itr == roomCreatures.end())
        return;
    for (Creature* creature : itr->second)
        out.push_back(creature);
}

struct TestScript
{
    Instance* instance = nullptr;
    ObjectGuid go_roomrunes[7];
    ObjectGuid go_emberseerin;
    ObjectGuid go_doors;
    std::vector<ObjectGuid> runecreaturelist[7];
    int bossState[64] = {};
    unsigned openedDoors = 0;

    void HandleGameObject(ObjectGuid, bool open, GameObject* go)
    {
        if (!open)
            go->state = GO_STATE_READY;
        else
            ++openedDoors;
    }
    void SetBossState(int type, int state) { bossState[type] = state; }
    int GetBossState(int type) const { return bossState[type]; }
''' + "\n" + store + "\n" + check + r'''
};

int main()
{
    Instance instance;
    TestScript script;
    script.instance = &instance;

    std::vector<GameObject> runes(7);
    std::vector<Creature> creatures;
    creatures.reserve(100);
    for (int i = 0; i < 7; ++i)
    {
        runes[i].entry = GO_HALL_RUNE_1 + i;
        runes[i].state = GO_STATE_ACTIVE;
        script.go_roomrunes[i] = ObjectGuid(10 + i);
        instance.gameObjects[script.go_roomrunes[i]] = &runes[i];

        int count = (i == 2 || i == 3) ? 8 : 6; // rooms 2 and 4 overflow the old [5] row
        for (int j = 0; j < count; ++j)
        {
            creatures.push_back(Creature{ObjectGuid(1000 + i * 10 + j), true});
            Creature* mob = &creatures.back();
            instance.creatures[mob->guid] = mob;
            roomCreatures[{ ObjectGuid(uint32(runes[i].entry)), DragonspireMobs[j % 3] }].push_back(mob);
        }
    }
    GameObject door1, door2;
    door1.entry = 9001;
    door2.entry = 9002;
    script.go_emberseerin = ObjectGuid(90);
    script.go_doors = ObjectGuid(91);
    instance.gameObjects[script.go_emberseerin] = &door1;
    instance.gameObjects[script.go_doors] = &door2;

    script.Dragonspireroomstore();
    for (int i = 0; i < 7; ++i)
        assert(script.runecreaturelist[i].size() == ((i == 2 || i == 3) ? 8u : 6u));

    script.Dragonspireroomcheck();
    for (int i = 0; i < 7; ++i)
    {
        assert(runes[i].state == GO_STATE_ACTIVE);
        assert(script.GetBossState(DATA_HALL_RUNE_1 + i) != DONE);
    }
    assert(script.GetBossState(DATA_DRAGONSPIRE_ROOM) != DONE);

    // Kill all eight mobs in room 2; the rune must still notice every stored guid.
    for (int j = 0; j < 8; ++j)
        instance.creatures[ObjectGuid(1000 + 2 * 10 + j)]->alive = false;
    script.Dragonspireroomcheck();
    assert(runes[2].state == GO_STATE_READY);
    assert(script.GetBossState(DATA_HALL_RUNE_1 + 2) == DONE);
    assert(script.GetBossState(DATA_DRAGONSPIRE_ROOM) != DONE);
    assert(runes[3].state == GO_STATE_ACTIVE);

    // Clearing stored events must not retain stale guids on the next store.
    script.Dragonspireroomstore();
    assert(script.runecreaturelist[2].size() == 8u);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-ubrs-runes-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: UBRS rune creature lists handle rooms with more than five spawns")
