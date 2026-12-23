#!/usr/bin/env python3
"""Guard spawn data zero-initialization and nullable phase-group lookups."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]


def block_at(text, start):
    brace = text.index("{", start)
    end, depth = brace + 1, 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


def struct_body(text, name):
    start = text.index(f"struct {name}")
    body = block_at(text, start)
    return body[body.index("{") + 1:body.rindex("}")]


creature_h = (root / "src/server/game/Entities/Creature/Creature.h").read_text()
gameobject_h = (root / "src/server/game/Entities/GameObject/GameObject.h").read_text()
creature_cpp = (root / "src/server/game/Entities/Creature/Creature.cpp").read_text()
gameobject_cpp = (root / "src/server/game/Entities/GameObject/GameObject.cpp").read_text()
object_mgr = (root / "src/server/game/Globals/ObjectMgr.cpp").read_text()
object_cpp = (root / "src/server/game/Entities/Object/Object.cpp").read_text()
aura_cpp = (root / "src/server/game/Spells/Auras/SpellAuraEffects.cpp").read_text()

creature_data = block_at(creature_h, creature_h.index("struct CreatureData"))
gameobject_data = block_at(gameobject_h, gameobject_h.index("struct GameObjectData"))

creature_phase = block_at(creature_cpp, creature_cpp.index("if (data && data->phaseGroup)"))
go_phase = block_at(gameobject_cpp, gameobject_cpp.index("if (data->phaseGroup)"))
for text in (creature_phase, go_phase):
    assert "if (std::vector<uint32> const* phasesInGroup = sDBCManager.GetPhasesForGroup(" in text
    assert "for (uint32 phaseId : *phasesInGroup)" in text
assert object_mgr.count(
    "(!sDBCManager.GetPhasesForGroup(data.phaseGroup) || sDBCManager.GetPhasesForGroup(data.phaseGroup)->empty())") >= 2
assert "if (std::vector<uint32> const* phasesInGroup = sDBCManager.GetPhasesForGroup(phaseGroup))" in object_cpp
assert "if (std::vector<uint32> const* phasesInGroup = sDBCManager.GetPhasesForGroup(GetMiscValueB()))" in aura_cpp


def scalar_fields(body, skip):
    fields = []
    for line in body.splitlines():
        line = line.split("//", 1)[0].strip()
        if not line or "(" in line or line in ("{", "}"):
            continue
        match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*(?:\{\}|=\s*[^;]+)?\s*;\s*$", line)
        if match and match.group(1) not in skip:
            fields.append(match.group(1))
    return fields


creature_fields = scalar_fields(struct_body(creature_h, "CreatureData"), {"dbData", "rotation"})
gameobject_fields = scalar_fields(struct_body(gameobject_h, "GameObjectData"), {"dbData", "rotation"})
assert "phaseGroup" in creature_fields and "phaseGroup" in gameobject_fields
assert "gameEventId" in creature_fields and "gameEventId" in gameobject_fields

creature_asserts = "\n".join(f"    assert(shared->{field} == 0);" for field in creature_fields)
gameobject_asserts = "\n".join(f"    assert(shared->{field} == 0);" for field in gameobject_fields)

source = r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <map>
#include <new>
#include <utility>
#include <vector>

using uint8 = std::uint8_t;
using uint16 = std::uint16_t;
using uint32 = std::uint32_t;
using int32 = std::int32_t;
using int8 = std::int8_t;

struct ObjectGuid
{
    using LowType = std::uint64_t;
};

enum GOState
{
    GO_STATE_ACTIVE = 0,
    GO_STATE_READY = 1
};

namespace G3D
{
struct Quat
{
    float x, y, z, w;
};
}
''' + creature_data + ";\n" + gameobject_data + ";\n" + r'''

struct DBCManager
{
    std::map<uint32, std::vector<uint32>> groups;

    std::vector<uint32> const* GetPhasesForGroup(uint32 group) const
    {
        auto itr = groups.find(group);
        return itr == groups.end() ? nullptr : &itr->second;
    }
};

DBCManager sDBCManager;

struct CreatureUnderTest
{
    std::vector<uint32> phased;

    void SetPhased(uint32 phaseId, bool, bool)
    {
        phased.push_back(phaseId);
    }

    void Run(CreatureData const* data)
    {
''' + creature_phase + r'''
    }
};

struct GameObjectUnderTest
{
    std::vector<uint32> phased;

    void SetPhased(uint32 phaseId, bool, bool)
    {
        phased.push_back(phaseId);
    }

    void Run(GameObjectData const* data)
    {
''' + go_phase + r'''
    }
};

int main()
{
    alignas(CreatureData) unsigned char creatureStorage[sizeof(CreatureData)];
    std::memset(creatureStorage, 0xA5, sizeof(creatureStorage));
    CreatureData* creature = new (creatureStorage) CreatureData();
    assert(creature->dbData);
    if (true)
    {
        CreatureData* shared = creature;
''' + creature_asserts + r'''
    }
    creature->~CreatureData();

    alignas(GameObjectData) unsigned char gameobjectStorage[sizeof(GameObjectData)];
    std::memset(gameobjectStorage, 0xA5, sizeof(gameobjectStorage));
    GameObjectData* gameobject = new (gameobjectStorage) GameObjectData();
    assert(gameobject->dbData);
    if (true)
    {
        GameObjectData* shared = gameobject;
''' + gameobject_asserts + r'''
    }
    gameobject->~GameObjectData();

    CreatureData creatureSpawn;
    CreatureUnderTest creatureScript;
    creatureSpawn.phaseGroup = 999; // unknown group returns nullptr and must be skipped
    creatureScript.Run(&creatureSpawn);
    assert(creatureScript.phased.empty());
    sDBCManager.groups[7] = { 11, 22 };
    creatureSpawn.phaseGroup = 7;
    creatureScript.Run(&creatureSpawn);
    assert((creatureScript.phased == std::vector<uint32>{ 11, 22 }));

    GameObjectData gameobjectSpawn;
    GameObjectUnderTest gameobjectScript;
    gameobjectSpawn.phaseGroup = 999;
    gameobjectScript.Run(&gameobjectSpawn);
    assert(gameobjectScript.phased.empty());
    gameobjectSpawn.phaseGroup = 7;
    gameobjectScript.Run(&gameobjectSpawn);
    assert((gameobjectScript.phased == std::vector<uint32>{ 11, 22 }));
}
'''

with tempfile.TemporaryDirectory(prefix="loa-spawn-phase-group-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: spawn data initializes every field and missing phase groups are skipped safely")
