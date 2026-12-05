#!/usr/bin/env python3
"""Verify timer ownership across normal completion, cancellation, reload and shutdown."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
engine = root / "src/server/game/LuaEngine"
header = (engine / "LuaEngine.h").read_text()
source = (engine / "LuaEngine.cpp").read_text()
manager = header[header.index("struct EventMgr\n"):header.index("\nclass Eluna\n")]
events = source[source.index("EventMgr::LuaEvent::LuaEvent("):source.index("// Lua taxi helper functions")]
shutdown = header.split("~Eluna()", 1)[1].split("lua_close(L)", 1)[0]
restart = source.split("void StartEluna(bool restart)", 1)[1].split("lua_close(sEluna->L)", 1)[0]
assert "m_EventMgr.RemoveEvents()" in shutdown and "m_EventMgr.RemoveEvents()" in restart

prefix = r'''
#include <algorithm>
#include <cassert>
#include <set>
#include <unordered_map>
#include "EventProcessor.h"
struct Object {};
struct lua_State { std::set<int> refs; };
constexpr int LUA_NOREF = -2, LUA_REGISTRYINDEX = -10000;
void luaL_unref(lua_State* state, int index, int ref)
{
    assert(index == LUA_REGISTRYINDEX && state && state->refs.erase(ref) == 1);
}
'''

engine_stub = r'''
struct Engine {
    lua_State* L = nullptr;
    EventMgr m_EventMgr;
    unsigned calls = 0;
    void BeginCall(int ref) { assert(L && L->refs.count(ref)); ++calls; }
    template<class T> void Push(lua_State*, T) {}
    void ExecuteCall(int, int) {}
};
Engine* sEluna;
'''

cases = r'''
int main()
{
    lua_State first{{1, 2, 3, 4, 5}}, next{{1}};
    EventProcessor external;
    int nativeCalls = 0;
    struct NativeEvent : BasicEvent {
        int& calls;
        explicit NativeEvent(int& count) : calls(count) {}
        bool Execute(uint64, uint32) override { ++calls; return true; }
    };
    external.AddEvent(new NativeEvent(nativeCalls), external.CalculateTime(2000));
    {
        Engine engine;
        sEluna = &engine;
        auto& mgr = engine.m_EventMgr;
        engine.L = &first;
        mgr.AddEvent(&mgr.GlobalEvents, 1, 10, 1);
        mgr.AddEvent(&mgr.GlobalEvents, 2, 10, 0);
        mgr.AddEvent(uint64(42), 3, 1000, 0);
        mgr.AddEvent(&external, 4, 1000, 0);
        mgr.AddEvent(&external, 5, 1000, 1);
        mgr.Update(10);
        assert(engine.calls == 2 && !first.refs.count(1));
        mgr.RemoveEvents(&external);
        assert(!mgr.GetEvent(&external, 4));
        mgr.RemoveEvents();
        assert(first.refs.empty());
        engine.L = &next;
        mgr.AddEvent(&external, 1, 5000, 1);
        mgr.Update(2000);
        external.Update(2000);
        assert(nativeCalls == 1 && engine.calls == 2 && next.refs.count(1));
        mgr.RemoveEvents();
        assert(next.refs.empty());
        engine.L = nullptr;
    }
    sEluna = nullptr;
    external.Update(5000);
    assert(nativeCalls == 1);
}
'''

common = root / "src/common"
with tempfile.TemporaryDirectory(prefix="eluna-timer-cleanup-") as directory:
    cpp = Path(directory) / "timers.cpp"
    exe = cpp.with_suffix("")
    cpp.write_text(prefix + manager + engine_stub + events + cases)
    subprocess.run([sys.argv[2], "-std=c++20", "-UNDEBUG", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", "-include", "algorithm", "-I", common, "-I", common / "Utilities",
                    cpp, common / "Utilities/EventProcessor.cpp", "-o", exe], check=True)
    subprocess.run([exe], check=True)
print("PASS: Lua timer ownership and independent native queue events")
