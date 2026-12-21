#!/usr/bin/env python3
"""Exercise LFGMgr::JoinLfg's group/member continuation queue guards.

Extracts the real group-restriction block from LFGMgr.cpp and compiles it
against a bounded group/queue double. With --verify-mutations, removes each
guard and confirms the regression test detects the missing rejection.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]
verify_mutations = "--verify-mutations" in sys.argv[3:]


def brace_block(text, start):
    brace = text.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[brace:end]


lfg = (root / "src/server/game/DungeonFinding/LFGMgr.cpp").read_text()
func_start = lfg.index("void LFGMgr::JoinLfg(Player* player, LfgRoles roles, LfgDungeonSet& dungeons, const std::string& comment)")
group_pos = lfg.index("else if (group)", func_start)
group_block = brace_block(lfg, group_pos)

prefix = r'''
#include <cassert>
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>
using uint8 = std::uint8_t;
using uint32 = std::uint32_t;
using uint32_t = std::uint32_t;
#define TC_LOG_DEBUG(...) ((void)0)

struct ObjectGuid {
    uint32 value = 0;
    bool operator<(ObjectGuid const& other) const { return value < other.value; }
    bool operator==(ObjectGuid const& other) const { return value == other.value; }
    uint32 GetCounter() const { return value; }
};
using LfgGuidSet = std::set<ObjectGuid>;
enum {
    LFG_JOIN_OK = 0, LFG_JOIN_FAILED, LFG_JOIN_TOO_MUCH_MEMBERS, LFG_JOIN_NOT_MEET_REQS,
    LFG_JOIN_PARTY_DESERTER, LFG_JOIN_USING_BG_SYSTEM, LFG_JOIN_DISCONNECTED, LFG_JOIN_TOO_MANY_QUEUES
};
enum { LFG_STATE_NONE = 0, LFG_STATE_QUEUED, LFG_STATE_DUNGEON, LFG_STATE_FINISHED_DUNGEON };
constexpr int LFG_SPELL_DUNGEON_DESERTER = 1, LFG_SPELL_DUNGEON_COOLDOWN = 2;
namespace rbac { constexpr int RBAC_PERM_JOIN_DUNGEON_FINDER = 1; }
enum Config { CONFIG_LFG_MULTIQUEUE_ENABLED };
struct World { bool multiQueue = false; bool getBoolConfig(Config) const { return multiQueue; } } world;
World* sWorld = &world;

struct Session { bool HasPermission(int) const { return true; } };
struct Player {
    ObjectGuid guid;
    Session* session = &defaultSession;
    bool deserter = false, cooldown = false, bg = false, arena = false;
    static inline Session defaultSession;
    ObjectGuid GetGUID() const { return guid; }
    Session* GetSession() const { return session; }
    bool HasAura(int id) const { return id == LFG_SPELL_DUNGEON_DESERTER ? deserter : cooldown; }
    bool InBattleground() const { return bg; }
    bool InArena() const { return arena; }
};
struct QueueInfo { uint32 State = LFG_STATE_DUNGEON; };
using PlayerQueueMap = std::map<uint32, QueueInfo>;
struct GroupReference {
    Player* player = nullptr;
    GroupReference* nextRef = nullptr;
    Player* GetSource() const { return player; }
    GroupReference* next() const { return nextRef; }
};
struct Group {
    bool raid = false, lfg = true;
    std::vector<GroupReference> references;
    uint32 GetMembersCount() const { return static_cast<uint32>(references.size()); }
    bool isRaidGroup() const { return raid; }
    bool isLFGGroup() const { return lfg; }
    GroupReference* GetFirstMember() { return references.empty() ? nullptr : &references.front(); }
};
struct LfgJoinResultData { int result = LFG_JOIN_OK; };

struct Harness {
    bool groupHasQueue = true;
    std::map<uint32, bool> memberHasQueue;
    std::map<uint32, PlayerQueueMap> memberQueues;

    uint32 GetGroupSize(bool) const { return 5; }
    bool HasQueueId(ObjectGuid guid, uint32) const {
        if (guid.value >= 1000)
            return groupHasQueue;
        auto itr = memberHasQueue.find(guid.value);
        return itr != memberHasQueue.end() && itr->second;
    }
    PlayerQueueMap const* GetPlayerQueues(ObjectGuid guid) const {
        auto itr = memberQueues.find(guid.value);
        return itr == memberQueues.end() || itr->second.empty() ? nullptr : &itr->second;
    }
    void CheckGroup(Group* group, bool isContinue, ObjectGuid gguid, uint32 queueId,
        LfgJoinResultData& joinData, LfgGuidSet& players)
    {
        bool partyOnCooldown = false;
        (void)partyOnCooldown;
        if (group) __GROUP_BLOCK__
    }
};
'''


def build_source(block):
    suffix = r'''
static void expect(Harness& harness, bool isContinue, bool groupQueue, bool firstQueue, bool secondQueue, int expected)
{
    harness.groupHasQueue = groupQueue;
    harness.memberHasQueue = {};
    harness.memberQueues = {};
    for (auto [id, hasQueue] : {std::pair<uint32, bool>{1, firstQueue}, {2, secondQueue}})
    {
        harness.memberHasQueue[id] = hasQueue;
        if (hasQueue)
            harness.memberQueues[id][77] = {LFG_STATE_DUNGEON};
    }
    Player first, second;
    first.guid.value = 1;
    second.guid.value = 2;
    Group group;
    group.references.resize(2);
    group.references[0].player = &first;
    group.references[0].nextRef = &group.references[1];
    group.references[1].player = &second;
    group.references[1].nextRef = nullptr;
    ObjectGuid groupGuid{1000};
    LfgJoinResultData joinData;
    LfgGuidSet players;
    harness.CheckGroup(&group, isContinue, groupGuid, 77, joinData, players);
    assert(joinData.result == expected);
    if (expected == LFG_JOIN_OK)
        assert(players.size() == 2);
}

int main()
{
    Harness harness;
    // Continuation must be rejected when the group or any member has no queue record.
    expect(harness, true, false, true, true, LFG_JOIN_FAILED);
    expect(harness, true, true, false, true, LFG_JOIN_FAILED);
    expect(harness, true, true, true, false, LFG_JOIN_FAILED);
    // Complete continuation queue records pass through the existing checks.
    expect(harness, true, true, true, true, LFG_JOIN_OK);
    // Ordinary (non-continuation) joins do not require pre-existing queue records.
    expect(harness, false, false, false, false, LFG_JOIN_OK);
    expect(harness, false, true, false, false, LFG_JOIN_OK);
}
'''
    return prefix.replace("__GROUP_BLOCK__", block) + suffix


def compile_and_run(directory, tag, source, expect_success):
    cpp = directory / f"{tag}.cpp"
    binary = directory / tag
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", str(cpp), "-o", str(binary)], check=True)
    result = subprocess.run([str(binary)], capture_output=True, text=True, env=dict(os.environ,
        ASAN_OPTIONS="halt_on_error=1:detect_leaks=1", UBSAN_OPTIONS="halt_on_error=1"))
    if expect_success and result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit(f"{tag} failed")
    if not expect_success and result.returncode == 0:
        raise SystemExit(f"mutation {tag} was not detected")


with tempfile.TemporaryDirectory(prefix="loa-lfg-continuation-") as directory:
    directory = Path(directory)
    base = build_source(group_block)
    compile_and_run(directory, "lfg_continuation", base, True)
    if verify_mutations:
        for tag, needle, replacement in (
            ("mutation_group_guard", "isContinue && !HasQueueId(gguid, queueId)", "false"),
            ("mutation_member_guard", "isContinue && !HasQueueId(member->GetGUID(), queueId)", "false"),
        ):
            assert needle in base
            compile_and_run(directory, tag, base.replace(needle, replacement, 1), False)

print("PASS: LFG continuations reject missing group and member queue records")
