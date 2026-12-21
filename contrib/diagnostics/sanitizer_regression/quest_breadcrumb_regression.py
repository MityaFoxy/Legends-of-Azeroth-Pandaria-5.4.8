#!/usr/bin/env python3
"""Exercise upstream #543 BreadcrumbForQuest core logic against stubs.

Extracts the real quest addon loader, breadcrumb player checks and the
breadcrumb-chain helper from source. Validates SQL/code field alignment,
breadcrumb gating by target availability, target blocking while a breadcrumb
is in the log, chained breadcrumbs and loop detection. With
--verify-mutations, checks that the regression rejects removed breadcrumb
gating and a shifted load field index.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]
verify_mutations = "--verify-mutations" in sys.argv[3:]


def function(text, signature):
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


quest_def_cpp = (root / "src/server/game/Quests/QuestDef.cpp").read_text()
player_cpp = (root / "src/server/game/Entities/Player/Player.cpp").read_text()
object_mgr_cpp = (root / "src/server/game/Globals/ObjectMgr.cpp").read_text()
quest_def_h = (root / "src/server/game/Quests/QuestDef.h").read_text()
player_h = (root / "src/server/game/Entities/Player/Player.h").read_text()

# Preserve the original const method signature for prebuilt module/script ABI.
assert "bool SatisfyQuestDependentQuests(Quest const* qInfo, bool msg) const;" in player_h

addon_loader = function(quest_def_cpp, "void Quest::LoadQuestTemplateAddon(Field* fields)")
dependent = function(player_cpp, "bool Player::SatisfyQuestDependentQuests(Quest const* qInfo, bool msg) const")
breadcrumb = function(player_cpp, "bool Player::SatisfyQuestBreadcrumbQuest(Quest const* qInfo, bool msg)")
dependent_breadcrumbs = function(player_cpp, "bool Player::SatisfyQuestDependentBreadcrumbQuests(Quest const* qInfo, bool msg) const")
chain = function(object_mgr_cpp, "static bool IsBreadcrumbLeadingTo(Quest const* quest, uint32 targetId)")

source = r'''
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <vector>
using uint8 = std::uint8_t;
using uint16 = std::uint16_t;
using uint32 = std::uint32_t;
using int32 = std::int32_t;

#define TC_LOG_DEBUG(...) ((void)0)
constexpr uint32 QUEST_SPECIAL_FLAGS_AUTO_ACCEPT = 0x0001;
constexpr uint32 QUEST_FLAGS_AUTO_ACCEPT = 0x0001;
constexpr uint32 QUEST_ERR_NONE = 0;
enum QuestStatus : uint32 { QUEST_STATUS_NONE = 0, QUEST_STATUS_COMPLETE = 1, QUEST_STATUS_FAILED = 2,
    QUEST_STATUS_INCOMPLETE = 3, QUEST_STATUS_REWARDED = 4 };

struct Field
{
    int32 number = 0;
    std::string text;
    uint8 GetUInt8() const { return static_cast<uint8>(number); }
    uint16 GetUInt16() const { return static_cast<uint16>(number); }
    uint32 GetUInt32() const { return static_cast<uint32>(number); }
    int32 GetInt32() const { return number; }
    std::string const& GetString() const { return text; }
};

struct ObjectMgr;
ObjectMgr* sObjectMgr = nullptr;

struct ObjectMgr
{
    std::unordered_map<uint32, struct Quest const*> templates;
    uint32 GetScriptId(std::string const&) const { return 77; }
    Quest const* GetQuestTemplate(uint32 id) const
    {
        auto itr = templates.find(id);
        return itr == templates.end() ? nullptr : itr->second;
    }
};

struct Quest
{
    uint32 id = 0;
    int32 breadcrumb = 0;
    std::vector<uint32> DependentBreadcrumbQuests;

    uint32 GetQuestId() const { return id; }
    int32 GetBreadcrumbForQuestId() const { return breadcrumb; }

    uint32 _maxLevel = 0, _allowableClasses = 0, _sourceSpellID = 0;
    int32 _prevQuestID = 0;
    uint32 _nextQuestID = 0;
    int32 _exclusiveGroup = 0;
    int32 _breadcrumbForQuestId = 0;
    uint32 _rewardMailTemplateId = 0, _rewardMailDelay = 0;
    uint32 _requiredSkillId = 0, _requiredSkillPoints = 0;
    uint32 _requiredMinRepFaction = 0, _requiredMaxRepFaction = 0;
    int32 _requiredMinRepValue = 0, _requiredMaxRepValue = 0;
    uint32 _sourceItemIdCount = 0, _specialFlags = 0, _scriptId = 0, _flags = 0;
    void LoadQuestTemplateAddon(Field* fields);
};

struct Player
{
    std::unordered_map<uint32, QuestStatus> statuses;
    std::unordered_map<uint32, bool> targetAvailable;
    bool previousOk = true;
    bool dependentPreviousOk = true;
    unsigned previousCalls = 0;
    unsigned dependentPreviousCalls = 0;
    unsigned canTakeCalls = 0;
    mutable unsigned responses = 0;

    bool SatisfyQuestPreviousQuest(Quest const*, bool) const { return const_cast<Player*>(this)->previousOk; }
    bool SatisfyQuestDependentPreviousQuests(Quest const*, bool) const { return const_cast<Player*>(this)->dependentPreviousOk; }
    bool CanTakeQuest(Quest const* q, bool msg)
    {
        ++canTakeCalls;
        auto itr = targetAvailable.find(q->GetQuestId());
        if (itr != targetAvailable.end() && !itr->second)
            return false;
        // Mirror the target-side breadcrumb log gate so a target with an
        // active breadcrumb is unavailable to its breadcrumb source.
        if (!SatisfyQuestDependentBreadcrumbQuests(q, msg))
            return false;
        return true;
    }
    QuestStatus GetQuestStatus(uint32 id) const
    {
        auto itr = statuses.find(id);
        return itr == statuses.end() ? QUEST_STATUS_NONE : itr->second;
    }
    void SendCanTakeQuestResponse(uint32) const { ++responses; }
    bool SatisfyQuestDependentQuests(Quest const* qInfo, bool msg) const;
    bool SatisfyQuestBreadcrumbQuest(Quest const* qInfo, bool msg);
    bool SatisfyQuestDependentBreadcrumbQuests(Quest const* qInfo, bool msg) const;
};
'''

body = "\n\n".join([chain, addon_loader, dependent, breadcrumb, dependent_breadcrumbs])
main = r'''
static ObjectMgr mgr;
static ObjectMgr* oldMgr;

static void TestAddonFieldMapping()
{
    Field fields[19];
    for (int i = 0; i < 19; ++i)
        fields[i].number = 1000 + i;
    fields[7].number = 25167;   // BreadcrumbForQuestId
    fields[8].number = 9001;    // RewardMailTemplateID
    fields[9].number = 9002;    // RewardMailDelay
    fields[10].number = 9003;   // RequiredSkillID
    fields[11].number = 9004;   // RequiredSkillPoints
    fields[12].number = 9005;   // RequiredMinRepFaction
    fields[13].number = 9006;   // RequiredMaxRepFaction
    fields[14].number = 9007;   // RequiredMinRepValue
    fields[15].number = 9008;   // RequiredMaxRepValue
    fields[16].number = 9;      // ProvidedItemCount
    fields[17].number = 0;      // SpecialFlags
    fields[18].text = "script";
    Quest q;
    q.LoadQuestTemplateAddon(fields);
    assert(q._breadcrumbForQuestId == 25167);
    assert(q._rewardMailTemplateId == 9001 && q._rewardMailDelay == 9002);
    assert(q._requiredSkillId == 9003 && q._requiredSkillPoints == 9004);
    assert(q._requiredMinRepFaction == 9005 && q._requiredMaxRepFaction == 9006);
    assert(q._requiredMinRepValue == 9007 && q._requiredMaxRepValue == 9008);
    assert(q._sourceItemIdCount == 9 && q._specialFlags == 0 && q._scriptId == 77);
}

static void TestBreadcrumbGating()
{
    Quest breadcrumbQuest;
    breadcrumbQuest.id = 101;
    breadcrumbQuest.breadcrumb = 201;
    Quest targetQuest;
    targetQuest.id = 201;
    mgr.templates[101] = &breadcrumbQuest;
    mgr.templates[201] = &targetQuest;

    Player p;
    // Target unavailable -> breadcrumb unavailable and response sent with msg.
    p.targetAvailable[201] = false;
    assert(!p.SatisfyQuestBreadcrumbQuest(&breadcrumbQuest, false));
    assert(p.responses == 0);
    assert(!p.SatisfyQuestBreadcrumbQuest(&breadcrumbQuest, true));
    assert(p.responses == 1);
    assert(p.canTakeCalls == 2);

    // Target available -> breadcrumb available.
    p.targetAvailable[201] = true;
    assert(p.SatisfyQuestBreadcrumbQuest(&breadcrumbQuest, true));
    assert(p.canTakeCalls == 3);

    // Missing target quest -> unavailable.
    Quest missing;
    missing.id = 102;
    missing.breadcrumb = 999;
    assert(!p.SatisfyQuestBreadcrumbQuest(&missing, true));
    assert(p.responses == 2);

    // Non-breadcrumb quest always passes.
    Quest plain;
    plain.id = 103;
    assert(p.SatisfyQuestBreadcrumbQuest(&plain, true));
}

static void TestDependentBreadcrumbs()
{
    Quest targetQuest;
    targetQuest.id = 301;
    targetQuest.DependentBreadcrumbQuests = {401, 402};
    Player p;
    p.statuses[401] = QUEST_STATUS_NONE;
    p.statuses[402] = QUEST_STATUS_NONE;
    assert(p.SatisfyQuestDependentBreadcrumbQuests(&targetQuest, true));
    assert(p.responses == 0);

    for (QuestStatus blocking : {QUEST_STATUS_INCOMPLETE, QUEST_STATUS_COMPLETE, QUEST_STATUS_FAILED})
    {
        p.statuses[401] = blocking;
        assert(!p.SatisfyQuestDependentBreadcrumbQuests(&targetQuest, false));
        assert(!p.SatisfyQuestDependentBreadcrumbQuests(&targetQuest, true));
    }
    assert(p.responses == 3);
    p.statuses[401] = QUEST_STATUS_REWARDED;
    p.statuses[402] = QUEST_STATUS_REWARDED;
    assert(p.SatisfyQuestDependentBreadcrumbQuests(&targetQuest, true));
    assert(p.responses == 3);
}

static void TestDependentQuestsComposition()
{
    Player p;
    Quest plain;
    plain.id = 501;
    p.previousOk = false;
    assert(!p.SatisfyQuestDependentQuests(&plain, false));
    p.previousOk = true;
    p.dependentPreviousOk = false;
    assert(!p.SatisfyQuestDependentQuests(&plain, false));
    p.dependentPreviousOk = true;
    assert(p.SatisfyQuestDependentQuests(&plain, false));

    Quest breadcrumbQuest;
    breadcrumbQuest.id = 502;
    breadcrumbQuest.breadcrumb = 602;
    Quest targetQuest;
    targetQuest.id = 602;
    mgr.templates[602] = &targetQuest;
    p.targetAvailable[602] = false;
    assert(!p.SatisfyQuestDependentQuests(&breadcrumbQuest, false));
    p.targetAvailable[602] = true;
    assert(p.SatisfyQuestDependentQuests(&breadcrumbQuest, true));

    // A breadcrumb in the log blocks the target through the real const method.
    targetQuest.DependentBreadcrumbQuests.push_back(603);
    Quest activeBreadcrumb;
    activeBreadcrumb.id = 603;
    mgr.templates[603] = &activeBreadcrumb;
    p.statuses[603] = QUEST_STATUS_INCOMPLETE;
    assert(!p.SatisfyQuestDependentQuests(&targetQuest, false));
    p.statuses[603] = QUEST_STATUS_REWARDED;
    assert(p.SatisfyQuestDependentQuests(&targetQuest, false));
}

static void TestBreadcrumbChainHelper()
{
    Quest a, b, c, cycle1, cycle2, other;
    a.id = 1; a.breadcrumb = 2;
    b.id = 2; b.breadcrumb = 3;
    c.id = 3; c.breadcrumb = 0;
    cycle1.id = 10; cycle1.breadcrumb = 11;
    cycle2.id = 11; cycle2.breadcrumb = 10;
    other.id = 20; other.breadcrumb = 21;
    mgr.templates[1] = &a;
    mgr.templates[2] = &b;
    mgr.templates[3] = &c;
    mgr.templates[10] = &cycle1;
    mgr.templates[11] = &cycle2;
    mgr.templates[20] = &other;

    assert(IsBreadcrumbLeadingTo(&a, 2));
    assert(IsBreadcrumbLeadingTo(&a, 3));
    assert(!IsBreadcrumbLeadingTo(&a, 1));
    assert(!IsBreadcrumbLeadingTo(&a, 20));
    assert(!IsBreadcrumbLeadingTo(&c, 3));
    // A long cycle terminates safely without claiming a target.
    assert(!IsBreadcrumbLeadingTo(&cycle1, 20));
}

int main()
{
    oldMgr = sObjectMgr;
    sObjectMgr = &mgr;
    TestAddonFieldMapping();
    TestBreadcrumbGating();
    TestDependentBreadcrumbs();
    TestDependentQuestsComposition();
    TestBreadcrumbChainHelper();
    sObjectMgr = oldMgr;
}
'''

base = source + "\n" + body + "\n" + main


def compile_and_run(directory, tag, code, expect_success):
    cpp = directory / f"{tag}.cpp"
    binary = directory / tag
    cpp.write_text(code)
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


with tempfile.TemporaryDirectory(prefix="loa-quest-breadcrumb-") as directory:
    directory = Path(directory)
    compile_and_run(directory, "breadcrumb", base, True)
    if verify_mutations:
        mutate_gate = base.replace(
            "    if (target && CanTakeQuest(target, false))\n        return true;",
            "    if (target)\n        return true;", 1)
        assert mutate_gate != base
        compile_and_run(directory, "mutation_breadcrumb_gate", mutate_gate, False)

        mutate_status = base.replace(
            "        if (status == QUEST_STATUS_INCOMPLETE || status == QUEST_STATUS_COMPLETE || status == QUEST_STATUS_FAILED)",
            "        if (status == QUEST_STATUS_INCOMPLETE || status == QUEST_STATUS_FAILED)", 1)
        assert mutate_status != base
        compile_and_run(directory, "mutation_target_block", mutate_status, False)

        mutate_fields = base.replace("    _breadcrumbForQuestId = fields[7].GetInt32();",
                                     "    _breadcrumbForQuestId = fields[8].GetInt32();", 1)
        assert mutate_fields != base
        compile_and_run(directory, "mutation_addon_field_shift", mutate_fields, False)

print("PASS: breadcrumb addon field mapping, target gating, log blocking, chain helper and mutations")
