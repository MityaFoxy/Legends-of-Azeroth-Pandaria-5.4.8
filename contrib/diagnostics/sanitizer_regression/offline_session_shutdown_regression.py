#!/usr/bin/env python3
"""Exercise the final and ordinary World::UpdateSessions ticks with a fixed clock."""
from pathlib import Path
import subprocess
import sys
import tempfile


root = Path(sys.argv[1])
world = (root / "src/server/game/World/World.cpp").read_text()
start = world.index("void World::UpdateSessions(")
update = world[start:world.index("\n}", start) + 2]

fixture = r"""
#include <array>
#include <cassert>
#include <cstdint>
#include <ctime>
#include <map>

using uint32 = std::uint32_t;
constexpr int CONFIG_INTERVAL_DISCONNECT_TOLERANCE = 0;
struct WorldSession;
struct WorldSessionFilter { explicit WorldSessionFilter(WorldSession*) {} };
std::array<int, 5> destroyed{};

struct WorldSession {
    uint32 id;
    bool hasPlayer = true;
    bool socketClosed = false;
    ~WorldSession() { ++destroyed.at(id); }
    uint32 GetAccountId() const { return id; }
    bool GetPlayer() const { return hasPlayer; }
    bool HandleSocketClosed() const { return socketClosed; }
    bool Update(uint32, WorldSessionFilter&) { return true; }
};

using SessionMap = std::map<uint32, WorldSession*>;
struct World {
    bool stopped = false;
    std::time_t now = 1000;
    SessionMap m_sessions, _offlineSessions;
    std::map<uint32, std::time_t> m_disconnects;
    struct { bool next(WorldSession*&) { return false; } } addSessQueue;
    void AddSession_(WorldSession*) { assert(false); }
    bool RemoveQueuedPlayer(WorldSession*) { return false; }
    bool getIntConfig(int) const { return false; }
    std::time_t time(std::time_t*) const { return now; }
    bool IsStopped() const { return stopped; }
    void UpdateSessions(uint32);
};
"""

cases = r"""
int main() {
    World world;
    world.m_sessions[1] = new WorldSession{1, true, true};
    world._offlineSessions[2] = new WorldSession{2};
    world.m_disconnects[2] = world.now - 61;
    world._offlineSessions[3] = new WorldSession{3, false};

    world.UpdateSessions(1);
    assert(world.m_sessions.empty());
    assert(world._offlineSessions.size() == 1 && world._offlineSessions.count(1));
    assert(destroyed[1] == 0 && destroyed[2] == 1 && destroyed[3] == 1);

    world.now += 60;
    world.m_sessions[4] = new WorldSession{4, true, true};
    world.UpdateSessions(1);
    assert(world._offlineSessions.size() == 2);

    world.stopped = true;
    world.UpdateSessions(1);
    assert(world._offlineSessions.empty());
    world.UpdateSessions(1);
    for (unsigned id = 1; id <= 4; ++id)
        assert(destroyed[id] == 1);
}
"""

with tempfile.TemporaryDirectory(prefix="loa-offline-shutdown-") as directory:
    source = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    source.write_text(fixture + update + cases)
    subprocess.run([sys.argv[2], "-std=c++20", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
