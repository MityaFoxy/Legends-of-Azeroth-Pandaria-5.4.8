#!/usr/bin/env python3
"""Verify ConditionMgr source-type names and safe ToString bounds."""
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


source_cpp = (root / "src/server/game/Conditions/ConditionMgr.cpp").read_text()
array_start = source_cpp.index(
    "char const* const ConditionMgr::StaticSourceTypeData[CONDITION_SOURCE_TYPE_MAX] =")
array_end = source_cpp.index("};", array_start) + 2
source_types = source_cpp[array_start:array_end]
tostring = method(source_cpp, "std::string Condition::ToString(")

assert "uint32(SourceType) < CONDITION_SOURCE_TYPE_MAX" in tostring
assert "ConditionMgr::StaticSourceTypeData[SourceType]" in tostring
assert "uint32(ConditionType) < CONDITION_MAX" in tostring
assert "ConditionMgr::StaticConditionTypeData[ConditionType].Name" in tostring

expected_names = [
    "None",
    "Creature Loot",
    "Disenchant Loot",
    "Fishing Loot",
    "GameObject Loot",
    "Item Loot",
    "Mail Loot",
    "Milling Loot",
    "Pickpocketing Loot",
    "Prospecting Loot",
    "Reference Loot",
    "Skinning Loot",
    "Spell Loot",
    "Spell Impl. Target",
    "Gossip Menu",
    "Gossip Menu Option",
    "Creature Vehicle",
    "Spell Expl. Target",
    "Spell Click Event",
    "Quest Accept",
    "Quest Show Mark",
    "Vehicle Spell",
    "SmartScript",
    "Npc Vendor",
    "Spell Proc",
    "Phase Definition",
    "Phase",
    "Graveyard",
    "AreaTrigger",
    "Terrain Swap",
    "Client Triggered AreaTrigger",
]
expected_body = ",\n".join(f'    "{name}"' for name in expected_names)
assert expected_body in source_types

source = r'''
#include <cassert>
#include <cstdint>
#include <iterator>
#include <sstream>
#include <string>

using uint8 = std::uint8_t;
using int32 = std::int32_t;
using uint32 = std::uint32_t;

enum ConditionSourceType : uint32
{
    CONDITION_SOURCE_TYPE_NONE = 0,
    CONDITION_SOURCE_TYPE_MAX = 31
};

enum ConditionTypes : uint32
{
    CONDITION_NONE = 0,
    CONDITION_SPARSE_NULL_NAME = 1,
    CONDITION_MAX = 2
};

struct ConditionMgr
{
    struct ConditionTypeInfo
    {
        char const* Name;
        bool HasConditionValue1;
        bool HasConditionValue2;
        bool HasConditionValue3;
    };

    static char const* const StaticSourceTypeData[CONDITION_SOURCE_TYPE_MAX];
    static ConditionTypeInfo const StaticConditionTypeData[CONDITION_MAX];

    static bool CanHaveSourceGroupSet(ConditionSourceType) { return false; }
    static bool CanHaveSourceIdSet(ConditionSourceType) { return false; }
};
''' + source_types + r'''

ConditionMgr::ConditionTypeInfo const ConditionMgr::StaticConditionTypeData[CONDITION_MAX] =
{
    { "None", false, false, false },
    { nullptr, false, false, false }
};

struct Condition
{
    ConditionSourceType SourceType = CONDITION_SOURCE_TYPE_NONE;
    uint32 SourceGroup = 0;
    int32 SourceEntry = 0;
    uint32 SourceId = 0;
    ConditionTypes ConditionType = CONDITION_NONE;

    std::string ToString(bool ext = false) const;
};
''' + tostring + r'''

int main()
{
    static_assert(std::size(ConditionMgr::StaticSourceTypeData) == CONDITION_SOURCE_TYPE_MAX);
    char const* expected[CONDITION_SOURCE_TYPE_MAX] =
    {
''' + expected_body + r'''
    };

    for (uint32 type = 0; type < CONDITION_SOURCE_TYPE_MAX; ++type)
        assert(ConditionMgr::StaticSourceTypeData[type] &&
            std::string(ConditionMgr::StaticSourceTypeData[type]) == expected[type]);

    Condition condition;
    for (uint32 type = 0; type < CONDITION_SOURCE_TYPE_MAX; ++type)
    {
        condition.SourceType = ConditionSourceType(type);
        std::string const text = condition.ToString();
        assert(text.find(expected[type]) != std::string::npos);
        assert(text.back() == ']');
    }

    condition.SourceType = ConditionSourceType(29);
    assert(condition.ToString().find("SourceType: 29 (Terrain Swap)") != std::string::npos);
    condition.SourceType = ConditionSourceType(30);
    assert(condition.ToString().find("SourceType: 30 (Client Triggered AreaTrigger)") != std::string::npos);

    for (uint32 value : { uint32(CONDITION_SOURCE_TYPE_MAX), uint32(-1) })
    {
        condition.SourceType = ConditionSourceType(value);
        assert(condition.ToString().find("(Unknown)") != std::string::npos);
    }

    condition.SourceType = CONDITION_SOURCE_TYPE_NONE;
    condition.ConditionType = CONDITION_NONE;
    assert(condition.ToString(true).find("ConditionType: 0 (None)") != std::string::npos);
    condition.ConditionType = CONDITION_SPARSE_NULL_NAME;
    assert(condition.ToString(true).find("(Unknown)") != std::string::npos);
    for (uint32 value : { uint32(CONDITION_MAX), uint32(-1) })
    {
        condition.ConditionType = ConditionTypes(value);
        assert(condition.ToString(true).find("(Unknown)") != std::string::npos);
    }
}
'''

with tempfile.TemporaryDirectory(prefix="loa-condition-source-log-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: ConditionMgr source names, null names and invalid indexes are logged safely")
