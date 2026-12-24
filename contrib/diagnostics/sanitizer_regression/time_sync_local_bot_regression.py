#!/usr/bin/env python3
"""Guard local-bot time sync skipping and empty/out-of-order response handling."""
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


misc = (root / "src/server/game/Handlers/MiscHandler.cpp").read_text()
player = (root / "src/server/game/Entities/Player/Player.cpp").read_text()
playerbot = (root / "modules/mod_playerbots/src/AI/PlayerbotAI.cpp").read_text()
movement = (root / "src/server/game/Handlers/MovementHandler.cpp").read_text()

handle = method(misc, "void WorldSession::HandleTimeSyncResp(WorldPackets::Misc::TimeSyncResponse& packet)")
assert "_player->m_timeSyncQueue.empty()" in handle
assert "counter != _player->m_timeSyncQueue.front()" in handle
assert "m_timeSyncQueue.front())\n        TC_LOG_DEBUG" not in handle
assert "return;" in handle
reset = method(player, "void Player::ResetTimeSync()")
assert "m_timeSyncQueue = std::queue<uint32>();" in reset
send = method(player, "void Player::SendTimeSync()")
assert "if (GetSession()->IsBot())" in send
assert "return;" in send
assert "m_timeSyncQueue.size() >= 6" in send
assert "m_timeSyncQueue.pop();" in send
assert "GetSession()->PlayerDisconnected()" in send
bot_case = playerbot[playerbot.index("case SMSG_TIME_SYNC_REQ:"):
                     playerbot.index("default:", playerbot.index("case SMSG_TIME_SYNC_REQ:"))]
assert "HandleTimeSyncResp" not in bot_case
assert "break;" in bot_case
adjust = method(movement, "uint32 WorldSession::AdjustClientMovementTime(uint32 time) const")
assert "if (_isBot)" in adjust
assert "return GameTime::GetGameTimeMS();" in adjust

source = r'''
#include <cassert>
#include <cstdint>
#include <queue>
#include <utility>
#include <vector>

using uint32 = std::uint32_t;
using int64 = std::int64_t;

namespace WorldPackets
{
namespace Misc
{
struct TimeSyncResponse
{
    uint32 Counter = 0;
    uint32 ClientTicks = 0;
};
}
}

uint32 currentTime = 1000;
uint32 getMSTime() { return currentTime; }
uint32 getMSTimeDiff(uint32 oldTime, uint32 newTime) { return newTime - oldTime; }

#define TC_LOG_DEBUG(...) ((void)0)

struct Player
{
    std::queue<uint32> m_timeSyncQueue;
    uint32 m_timeSyncClient = 0;
    uint32 m_timeSyncServer = 0;
};

struct WorldSession
{
    Player* _player = nullptr;
    std::vector<std::pair<int64, uint32>>* _timeSyncClockDeltaQueue = nullptr;
    unsigned computed = 0;

    uint32 GetLatency() const { return 0; }
    void ComputeNewClockDelta() { ++computed; }
    void HandleTimeSyncResp(WorldPackets::Misc::TimeSyncResponse& packet);
};
''' + "\n" + handle + r'''

int main()
{
    Player player;
    WorldSession session;
    session._player = &player;
    std::vector<std::pair<int64, uint32>> deltas;
    session._timeSyncClockDeltaQueue = &deltas;

    WorldPackets::Misc::TimeSyncResponse packet;
    packet.Counter = 7;
    packet.ClientTicks = 500;
    session.HandleTimeSyncResp(packet); // empty queue: ignored without crash
    assert(player.m_timeSyncQueue.empty());
    assert(deltas.empty() && session.computed == 0);

    player.m_timeSyncQueue.push(1);
    player.m_timeSyncQueue.push(2);
    player.m_timeSyncServer = 900;
    packet.Counter = 2;
    session.HandleTimeSyncResp(packet); // wrong front counter: do not pop another probe
    assert(player.m_timeSyncQueue.size() == 2 && player.m_timeSyncQueue.front() == 1);
    assert(deltas.empty() && session.computed == 0);

    packet.Counter = 1;
    session.HandleTimeSyncResp(packet);
    assert(player.m_timeSyncQueue.size() == 1 && player.m_timeSyncQueue.front() == 2);
    assert(deltas.size() == 1 && session.computed == 1);

    packet.Counter = 2;
    session.HandleTimeSyncResp(packet);
    assert(player.m_timeSyncQueue.empty());
    assert(deltas.size() == 2 && session.computed == 2);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-time-sync-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: local bots skip time sync and empty/wrong responses do not pop the queue")
