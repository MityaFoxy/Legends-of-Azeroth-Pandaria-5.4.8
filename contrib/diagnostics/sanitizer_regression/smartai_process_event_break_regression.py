#!/usr/bin/env python3
"""Guard SmartAI no-param event actions from falling through into the next case group."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]

smart_cpp = (root / "src/server/game/AI/SmartScripts/SmartScript.cpp").read_text()
start = smart_cpp.index("//no params\n        case SMART_EVENT_AGGRO:")
end = smart_cpp.index("        case SMART_EVENT_IS_BEHIND_TARGET:", start)
grouped_cases = smart_cpp[start:end]
assert "case SMART_EVENT_GOSSIP_HELLO:" in grouped_cases
assert "case SMART_EVENT_FOLLOW_COMPLETED:" in grouped_cases
assert "case SMART_EVENT_ON_SPELLCLICK:" in grouped_cases
assert "case SMART_EVENT_ON_GO_REPORT_USE:" in grouped_cases

source = r'''
#include <cassert>
#include <cstdint>

using uint32 = std::uint32_t;

enum SmartEventId : uint32
{
    SMART_EVENT_AGGRO,
    SMART_EVENT_DEATH,
    SMART_EVENT_EVADE,
    SMART_EVENT_REACHED_HOME,
    SMART_EVENT_CHARMED,
    SMART_EVENT_CHARMED_TARGET,
    SMART_EVENT_CORPSE_REMOVED,
    SMART_EVENT_AI_INIT,
    SMART_EVENT_TRANSPORT_ADDPLAYER,
    SMART_EVENT_TRANSPORT_REMOVE_PLAYER,
    SMART_EVENT_QUEST_ACCEPTED,
    SMART_EVENT_QUEST_OBJ_COMPLETION,
    SMART_EVENT_QUEST_COMPLETION,
    SMART_EVENT_QUEST_REWARDED,
    SMART_EVENT_QUEST_FAIL,
    SMART_EVENT_JUST_SUMMONED,
    SMART_EVENT_RESET,
    SMART_EVENT_JUST_CREATED,
    SMART_EVENT_GOSSIP_HELLO,
    SMART_EVENT_FOLLOW_COMPLETED,
    SMART_EVENT_ON_SPELLCLICK,
    SMART_EVENT_ON_GO_REPORT_USE
};

struct Unit {};
struct SpellInfo {};
struct GameObject {};

struct SmartScriptHolder
{
    uint32 event_id = 0;
    struct
    {
        struct
        {
            uint32 filter = 0;
        } gossipHello;
    } event;
};

struct SmartScript
{
    uint32 calls = 0;
    SmartScriptHolder const* lastEvent = nullptr;
    Unit* lastUnit = nullptr;
    uint32 lastVar0 = 0;
    uint32 lastVar1 = 0;
    bool lastBvar = false;
    SpellInfo const* lastSpell = nullptr;
    GameObject* lastGob = nullptr;

    void ProcessAction(SmartScriptHolder& e, Unit* unit = nullptr, uint32 var0 = 0,
                       uint32 var1 = 0, bool bvar = false,
                       SpellInfo const* spell = nullptr, GameObject* gob = nullptr)
    {
        ++calls;
        lastEvent = &e;
        lastUnit = unit;
        lastVar0 = var0;
        lastVar1 = var1;
        lastBvar = bvar;
        lastSpell = spell;
        lastGob = gob;
    }

    void ProcessGroupedEvent(SmartScriptHolder& e, Unit* unit, uint32 var0,
                             uint32 var1, bool bvar, SpellInfo const* spell,
                             GameObject* gob)
    {
        switch (e.event_id)
        {
''' + grouped_cases + r'''
            default:
                assert(false);
        }
    }
};

int main()
{
    SmartScript script;
    Unit unit;
    SpellInfo spell;
    GameObject gob;

    SmartScriptHolder event;
    auto run = [&](uint32 eventId, uint32 filter, uint32 var0)
    {
        event.event_id = eventId;
        event.event.gossipHello.filter = filter;
        script.calls = 0;
        script.lastEvent = nullptr;
        script.lastUnit = nullptr;
        script.lastVar0 = 0;
        script.lastVar1 = 0;
        script.lastBvar = false;
        script.lastSpell = nullptr;
        script.lastGob = nullptr;
        script.ProcessGroupedEvent(event, &unit, var0, 0, false, &spell, &gob);
        return script.calls;
    };

    // Every no-parameter event (including JUST_SUMMONED and GOSSIP_HELLO)
    // must execute its action once, not fall through into FOLLOW_COMPLETED.
    for (uint32 eventId = SMART_EVENT_AGGRO; eventId <= SMART_EVENT_GOSSIP_HELLO; ++eventId)
        assert(run(eventId, 0, 0) == 1);

    // GOSSIP_HELLO filter contract: 1 skips OnReportUse (var0 true),
    // 2 skips OnGossipHello (var0 false), other values always execute.
    assert(run(SMART_EVENT_GOSSIP_HELLO, 0, 0) == 1);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 0, 1) == 1);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 1, 0) == 1);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 1, 1) == 0);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 2, 0) == 0);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 2, 1) == 1);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 3, 0) == 1);
    assert(run(SMART_EVENT_GOSSIP_HELLO, 3, 1) == 1);

    // The directly following shared group still executes exactly once.
    for (uint32 eventId = SMART_EVENT_FOLLOW_COMPLETED; eventId <= SMART_EVENT_ON_GO_REPORT_USE; ++eventId)
    {
        assert(run(eventId, 0, 0) == 1);
        assert(run(eventId, 2, 0) == 1);
    }

    // Action arguments and script references must be forwarded unchanged.
    event.event_id = SMART_EVENT_JUST_SUMMONED;
    event.event.gossipHello.filter = 0;
    script.calls = 0;
    script.ProcessGroupedEvent(event, &unit, 5, 9, true, &spell, &gob);
    assert(script.calls == 1);
    assert(script.lastEvent == &event);
    assert(script.lastUnit == &unit);
    assert(script.lastVar0 == 5);
    assert(script.lastVar1 == 9);
    assert(script.lastBvar);
    assert(script.lastSpell == &spell);
    assert(script.lastGob == &gob);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-smartai-event-break-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: SmartAI no-param events execute once; GOSSIP_HELLO filters and following group intact")
