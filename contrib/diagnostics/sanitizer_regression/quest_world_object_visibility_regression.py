#!/usr/bin/env python3
"""Stage the real UpdateForQuestWorldObjects body and check transfer guard."""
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
update = method(player_cpp, "void Player::UpdateForQuestWorldObjects()")
guard = "if (!IsInWorld() || m_clientGUIDs.empty())"
assert guard in update
assert update.index(guard) < update.index("GetMapId()")
assert update.index(guard) < update.index("GetMap()")

source = r'''
#include <cassert>
#include <csignal>
#include <cstdint>
#include <map>
#include <set>
#include <stdexcept>
#include <vector>

using uint32 = std::uint32_t;

enum
{
    UNIT_FIELD_NPC_FLAGS = 42,
    UNIT_NPC_FLAG_SPELLCLICK = 1
};

struct Guid
{
    int id;
    bool gameObject;

    bool IsGameObject() const { return gameObject; }
    bool IsCreatureOrVehicle() const { return !gameObject; }
    bool operator<(Guid const& other) const { return id < other.id; }
};

using ClientGUIDs = std::set<Guid>;

struct WorldPacket { };

struct UpdateData
{
    int mapId;
    unsigned blocks = 0;

    explicit UpdateData(int map) : mapId(map) { }
    void BuildPacket(WorldPacket*) { }
};

struct Player;

struct QuestObject
{
    unsigned updates = 0;

    void BuildValuesUpdateBlockForPlayer(UpdateData* data, Player*)
    {
        ++updates;
        ++data->blocks;
    }
};

struct GameObject : QuestObject { };

struct Creature : QuestObject
{
    unsigned forcedUpdates = 0;

    bool HasFlag(int, int) const { return true; }
    uint32 GetEntry() const { return 7001; }
    void ForceValuesUpdateAtIndex(int) { ++forcedUpdates; }
};

struct SpellClickEntry
{
    struct Second
    {
        uint32 spellId = 9001;
    } second;
};

using SpellClickInfoContainer = std::vector<SpellClickEntry>;
using SpellClickInfoMapBounds =
    std::pair<SpellClickInfoContainer::const_iterator, SpellClickInfoContainer::const_iterator>;

struct ObjectMgr
{
    SpellClickInfoContainer clicks = SpellClickInfoContainer(1);

    SpellClickInfoMapBounds GetSpellClickInfoMapBounds(uint32)
    {
        return { clicks.cbegin(), clicks.cend() };
    }
};

ObjectMgr objectMgr;
ObjectMgr* sObjectMgr = &objectMgr;

struct ConditionMgr
{
    bool hasConditions = true;

    bool GetConditionsForSpellClickEvent(uint32, uint32)
    {
        return hasConditions;
    }
};

ConditionMgr conditionMgr;
ConditionMgr* sConditionMgr = &conditionMgr;

struct Map
{
    std::map<int, GameObject> objects;
    std::map<int, Creature> creatures;

    GameObject* GetGameObject(Guid guid)
    {
        auto itr = objects.find(guid.id);
        return itr == objects.end() ? nullptr : &itr->second;
    }
};

struct Session
{
    unsigned packets = 0;

    void SendPacket(WorldPacket*) { ++packets; }
};

struct Player
{
    bool inWorld = true;
    bool mapAccessed = false;
    ClientGUIDs m_clientGUIDs;
    Map map;
    Session session;

    bool IsInWorld() const { return inWorld; }

    int GetMapId() const
    {
        if (!inWorld)
            throw std::runtime_error("GetMapId called during leave-map transfer");
        return 1001;
    }

    Map* GetMap()
    {
        mapAccessed = true;
        if (!inWorld)
            throw std::runtime_error("Old map accessed during leave-map transfer");
        return &map;
    }

    Session* GetSession() { return &session; }
    void UpdateForQuestWorldObjects();
};

struct ObjectAccessor
{
    static Creature* GetCreatureOrPetOrVehicle(Player& player, Guid guid)
    {
        auto itr = player.map.creatures.find(guid.id);
        return itr == player.map.creatures.end() ? nullptr : &itr->second;
    }
};
''' + update + r'''

int main()
{
    Player player;
    for (int i = 0; i < 8; ++i)
    {
        player.m_clientGUIDs.insert({ i, i < 3 });
        if (i < 3)
            player.map.objects.emplace(i, GameObject{});
        else
            player.map.creatures.emplace(i, Creature{});
    }

    // Leaving an LFG group can teleport the player before the caller refreshes
    // quest objects. The cached visibility must not reach the old map.
    player.inWorld = false;
    player.UpdateForQuestWorldObjects();
    assert(!player.mapAccessed);
    assert(player.session.packets == 0);
    for (auto const& entry : player.map.objects)
        assert(entry.second.updates == 0);
    for (auto const& entry : player.map.creatures)
        assert(entry.second.updates == 0 && entry.second.forcedUpdates == 0);

    // In-world refresh remains unchanged and includes all cached objects.
    player.inWorld = true;
    player.UpdateForQuestWorldObjects();
    assert(player.mapAccessed);
    assert(player.session.packets == 1);
    for (auto const& entry : player.map.objects)
        assert(entry.second.updates == 1);
    for (auto const& entry : player.map.creatures)
        assert(entry.second.updates == 0 && entry.second.forcedUpdates == 1);

    // An empty visibility set still sends nothing.
    player.m_clientGUIDs.clear();
    player.UpdateForQuestWorldObjects();
    assert(player.session.packets == 1);
    for (auto const& entry : player.map.objects)
        assert(entry.second.updates == 1);
    for (auto const& entry : player.map.creatures)
        assert(entry.second.updates == 0 && entry.second.forcedUpdates == 1);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-quest-object-visibility-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: quest object refresh skips leave-map transfer and preserves live visibility")
