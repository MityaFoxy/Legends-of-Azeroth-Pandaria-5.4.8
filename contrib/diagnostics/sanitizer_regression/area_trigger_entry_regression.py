#!/usr/bin/env python3
"""Exercise the world's AreaTrigger entry gate and spherical and box boundaries."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / 'src/server/game'
player = (root / 'Entities/Player/Player.cpp').read_text()
player_body = player.split('bool Player::IsInAreaTrigger(const AreaTriggerEntry *areaTrigger) const', 1)[1].split('void Player::SetGameMaster(', 1)[0]
position = (root / 'Entities/Object/Position.cpp').read_text()
box_start = position.index('bool Position::IsWithinBox(')
box_end = position.index('bool Position::IsWithinVerticalCylinder(', box_start)
handler = (root / 'Handlers/MiscHandler.cpp').read_text().split('void WorldSession::HandleAreaTriggerOpcode(', 1)[1]
gate = next(line.strip() for line in handler.splitlines() if line.strip().startswith('if (player->GetMapId() != atEntry->ContinentID'))
exit_guard = handler.index('if (!entered)\n        return;')
assert handler.index('if (player->IsAlive() && entered)') < exit_guard < handler.index('sObjectMgr->GetAreaTrigger(areaTriggerId)')

code = r'''
#include <algorithm>
#include <cassert>
#include <cmath>

struct Position {
    float x = 0, y = 0, z = 0, orientation = 0;
    float GetPositionX() const { return x; }
    float GetPositionY() const { return y; }
    float GetPositionZ() const { return z; }
    float GetOrientation() const { return orientation; }
    bool IsWithinBox(Position const&, float, float, float) const;
};
BOX_FUNCTION

struct AreaTriggerEntry {
    int ContinentID = 0, ShapeType = 0;
    struct { float X = 0, Y = 0, Z = 0; } Pos;
    float BoxYaw = 0, Radius = 9, BoxLength = 0, BoxWidth = 0, BoxHeight = 0;
};

struct Player : Position {
    int map = 0;
    int GetMapId() const { return map; }
    float GetDistance(float a, float b, float c) const {
        return std::max(0.f, std::hypot(x - a, y - b, z - c) - 1.5f);
    }
    bool IsWithinVerticalCylinder(Position const&, float, float) const {
        assert(false && "unexpected cylinder in sphere or box case");
        return false;
    }
    bool IsInAreaTrigger(AreaTriggerEntry const* areaTrigger) const TRIGGER_BODY
};

bool accepted(Player const* player, AreaTriggerEntry const* atEntry, bool entered) {
    REJECTION_GATE
        return false;
    return true;
}

int main() {
    AreaTriggerEntry trigger;
    Player player;
    player.z = 10.4f;
    assert(accepted(&player, &trigger, true));
    player.z = 10.6f;
    assert(!accepted(&player, &trigger, true));
    assert(accepted(&player, &trigger, false));
    player.z = 0;
    assert(accepted(&player, &trigger, false));
    player.map = 1;
    assert(!accepted(&player, &trigger, true));
    assert(!accepted(&player, &trigger, false));

    // Positions observed at the inn at Nozzlepot's Outpost (AreaTrigger 6131).
    trigger.ContinentID = player.map;
    trigger.ShapeType = 1;
    trigger.Pos = {1175.26f, -3390.94f, 91.91f};
    trigger.BoxLength = 8;
    trigger.BoxWidth = 8;
    trigger.BoxHeight = 11;
    player.x = 1172.90f;
    player.y = -3390.81f;
    player.z = 91.91f;
    assert(accepted(&player, &trigger, true));
    player.x = 1170.18f;
    assert(!accepted(&player, &trigger, true));
    assert(accepted(&player, &trigger, false));
    player.x = trigger.Pos.X;
    player.z = trigger.Pos.Z + 5.4f;
    assert(accepted(&player, &trigger, true));
    player.z = trigger.Pos.Z - 5.6f;
    assert(!accepted(&player, &trigger, true));

    // The long local X axis of a rotated rectangular room points along world Y.
    trigger.BoxLength = 12;
    trigger.BoxWidth = 2;
    trigger.BoxYaw = std::acos(-1.f) / 2;
    player.z = trigger.Pos.Z;
    player.y = trigger.Pos.Y + 4;
    assert(accepted(&player, &trigger, true));
    player.x = trigger.Pos.X + 4;
    player.y = trigger.Pos.Y;
    assert(!accepted(&player, &trigger, true));
}
'''.replace('BOX_FUNCTION', position[box_start:box_end]).replace('TRIGGER_BODY', player_body).replace('REJECTION_GATE', gate)

with tempfile.TemporaryDirectory(prefix='area-trigger-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
