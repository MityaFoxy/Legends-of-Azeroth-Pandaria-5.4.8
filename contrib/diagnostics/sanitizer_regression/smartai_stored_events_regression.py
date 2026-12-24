#!/usr/bin/env python3
"""Guard SmartAI stored timed-event mutation during OnUpdate traversal."""
from pathlib import Path
import os
import re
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


smart_header = (root / "src/server/game/AI/SmartScripts/SmartScript.h").read_text()
smart_cpp = (root / "src/server/game/AI/SmartScripts/SmartScript.cpp").read_text()
declaration = re.search(r"(std::list<SmartScriptHolder>|SmartAIEventList)\s+mStoredEvents;", smart_header)
assert declaration, "mStoredEvents declaration not found"
assert declaration.group(1) == "std::list<SmartScriptHolder>", \
    "mStoredEvents must remain a std::list so push_back cannot invalidate traversal"
remove_stored = method(smart_header, "void RemoveStoredEvent (uint32 id)")
assert "for (auto i = mStoredEvents.begin();" in remove_stored

loop_start = smart_cpp.index("if (!mStoredEvents.empty())")
loop_brace = smart_cpp.index("{", loop_start)
loop_end, depth = loop_brace + 1, 1
while depth:
    depth += (smart_cpp[loop_end] == "{") - (smart_cpp[loop_end] == "}")
    loop_end += 1
stored_loop = smart_cpp[loop_start:loop_end]
assert "std::size_t const storedCount = mStoredEvents.size();" in stored_loop
assert "processed < storedCount" in stored_loop
assert "SmartAIEventList::iterator" not in stored_loop

source = r'''
#include <cassert>
#include <cstdint>
#include <list>

using uint32 = std::uint32_t;

struct SmartScriptHolder
{
    uint32 event_id = 0;
    uint32 timer = 0;
};

using SmartAIEventList = std::list<SmartScriptHolder>;
''' + r'''

struct SmartScript
{
    std::list<SmartScriptHolder> mStoredEvents;
    uint32 diff = 1;
    uint32 updates = 0;
    uint32 pushed = 0;

    void UpdateTimer(SmartScriptHolder& e, uint32)
    {
        assert(e.event_id == 1 || e.event_id == 2);
        ++updates;
        if (!pushed)
        {
            pushed = 1;
            SmartScriptHolder added;
            added.event_id = 2;
            added.timer = 100;
            mStoredEvents.push_back(added);
        }
    }
''' + remove_stored + r'''

    void RunOnUpdateStoredLoop()
    {
        uint32 const diff = 1;
''' + stored_loop + r'''
    }
};

int main()
{
    SmartScript script;
    script.mStoredEvents.push_back(SmartScriptHolder{1, 50});
    script.RunOnUpdateStoredLoop();
    assert(script.updates == 1); // only the event present at pass start is processed this tick
    assert(script.mStoredEvents.size() == 2); // newly appended event survives for the next tick

    script.RunOnUpdateStoredLoop();
    assert(script.updates == 3); // next tick processes both stored events, still without a chain in one pass

    script.RemoveStoredEvent(1);
    assert(script.mStoredEvents.size() == 1);
    assert(script.mStoredEvents.front().event_id == 2);
    script.RemoveStoredEvent(999);
    assert(script.mStoredEvents.size() == 1);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-smartai-stored-events-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: SmartAI stored timed events stay safe and process new events on the next tick")
