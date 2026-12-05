#!/usr/bin/env python3
"""Exercise LuaPlayer::SendMailMenu with a full GUID and a missing object."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / 'src/server/game/LuaEngine/PlayerMethods.cpp').read_text()
body = source.split('    int SendMailMenu(lua_State* L, Player* player)', 1)[1].split('\n    int SendTaxiMenu', 1)[0]
program = r'''
#include <cassert>
#include <cstdint>
using uint64 = std::uint64_t;
struct lua_State {};
struct Guid { uint64 value; uint64 GetCounter() const { return value & 0xffffffffULL; } };
struct GameObject { Guid id; Guid GetGUID() const { return id; } };
struct Lua { GameObject* object = nullptr; GameObject* CHECK_GAMEOBJECT(lua_State*, int) { return object; } } lua;
Lua* sEluna = &lua;
struct WorldPacket { WorldPacket(int, int) {} WorldPacket& operator<<(uint64) { return *this; } };
constexpr int SMSG_SHOW_MAILBOX = 1;
struct Session { int shown = 0; int handled = 0; Guid id{}; void SendShowMailBox(Guid guid) { ++shown; id = guid; }
    void HandleGetMailList(WorldPacket&) { ++handled; } };
struct Player { Session session; Session* GetSession() { return &session; } };
int SendMailMenu(lua_State* L, Player* player) BODY
int main() {
    lua_State state; Player player;
    assert(SendMailMenu(&state, &player) == 0);
    assert(player.session.shown == 0 && player.session.handled == 0);
    GameObject mailbox{{0xf110000012345678ULL}}; lua.object = &mailbox;
    assert(SendMailMenu(&state, &player) == 0);
    assert(player.session.shown == 1 && player.session.handled == 0);
    assert(player.session.id.value == mailbox.id.value);
}
'''.replace('BODY', body)
with tempfile.TemporaryDirectory(prefix='eluna-mail-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(program)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
