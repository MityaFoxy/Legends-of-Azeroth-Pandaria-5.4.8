#!/usr/bin/env python3
"""Guard the production/test split of Arathi Basin playerbot behavior.

The full server build validates the real translation units. These assertions catch
accidental moves of objective behavior back into the opt-in load-test controller,
or bypasses of native queue, spell and battleground handlers.
"""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])

config = (root / "modules/mod_playerbots/src/Utils/PlayerbotAIConfig.cpp").read_text()
module = (root / "modules/mod_playerbots/src/mod_playerbots.cpp").read_text()
ai = (root / "modules/mod_playerbots/src/AI/PlayerbotAI.cpp").read_text()
production = (root / "modules/mod_playerbots/src/Manager/ArathiBasinPlayerbot.cpp").read_text()
test_controller = (root / "modules/mod_playerbots/src/Manager/BattlegroundTestController.cpp").read_text()
release_spirit = (root / "modules/mod_playerbots/src/strategy/Dead/ReleaseSpiritAction.cpp").read_text()
auto_release = release_spirit[
    release_spirit.index("bool AutoReleaseSpiritAction::Execute"):
    release_spirit.index("bool AutoReleaseSpiritAction::isUseful")
]

for setting in (
    'GetBoolDefault("AiPlayerbot.RandomBotJoinBG", true)',
    'GetBoolDefault("AiPlayerbot.RandomBotAutoJoinBG", false)',
    'GetIntDefault("AiPlayerbot.RandomBotAutoJoinBGABCount", 1)',
    'GetStringDefault("AiPlayerbot.RandomBotAutoJoinABBrackets", "16")',
):
    assert setting in config, setting

assert "ArathiBasinPlayerbot::Update(diff)" in module
assert "BattlegroundTest::Update(diff)" in module
assert "ArathiBasinPlayerbot::DoNextAction(this)" in ai
assert "BattlegroundTest::DoNextAction" not in ai

for native_contract in (
    "HandleBattlemasterJoinOpcode(joinPkt)",
    "HandleBattleFieldPortOpcode(portPkt)",
    "HandleBattlefieldLeaveOpcode(leavePkt)",
    "bot->CastSpell(banner, OPENING_SPELL_ID, false)",
    "spell->m_targets.GetGOTargetGUID() == banner->GetGUID()",
    "FindFriendlyBannerCapturer(bot, banner, false)",
    "ApproachReserved(bot, state, x, y)",
    "lastMoveFailure == MoveFailure::Route",
):
    assert native_contract in production, native_contract

assert "EventPlayerClickedOnFlag" not in production
assert "TeleportTo(" not in production
assert "sPlayerbotAIConfig->battlegroundTest" in production

for lifecycle_contract in (
    "HandleBattlemasterJoinOpcode(joinPkt)",
    "HandleBattleFieldPortOpcode(portPkt)",
    "HandleAreaSpiritHealerQueueOpcode(queuePkt)",
    "HandleBattlefieldLeaveOpcode(leavePkt)",
    "LogState(bot, state",
):
    assert lifecycle_contract in test_controller, lifecycle_contract

for objective_symbol in (
    "SelectObjective(",
    "ObjectiveMovement",
    "UseBanner(",
    "OPENING_SPELL_ID",
    "CastSpell(",
):
    assert objective_symbol not in test_controller, objective_symbol

assert 'AI_VALUE(GuidVector, "nearest npcs")' not in auto_release
assert "FindNearestCreature(entry" in auto_release
assert "HandleAreaSpiritHealerQueueOpcode(queuePkt)" in auto_release

# Replay the overlap decision with the two players who occupied the same point
# in instance 3, then change only their battleground team and GUID priority.
separation = production[production.index("class CombatSeparationMovement"):]
scan = separation[separation.index("bool overlapping ="):separation.index("if (!overlapping)")]
fixture = r"""
#include <cassert>
#include <cmath>
#include <vector>

struct Player;
struct Reference {
    Player* source;
    Player* GetSource() const { return source; }
};
struct Map {
    std::vector<Reference> players;
    auto const& GetPlayers() const { return players; }
};
struct Player {
    unsigned guid, team;
    float x = 911.2129f, y = 1006.41284f, z = -57.678036f;
    bool alive = true, moving = false;
    Map* map = nullptr;
    Map* GetMap() const { return map; }
    Player const& GetGUID() const { return *this; }
    unsigned GetCounter() const { return guid; }
    unsigned GetBGTeam() const { return team; }
    bool IsAlive() const { return alive; }
    bool isMoving() const { return moving; }
    float GetPositionX() const { return x; }
    float GetPositionY() const { return y; }
    float GetPositionZ() const { return z; }
};

bool shouldSeparate(Player* bot) {
""" + scan + r"""
    return overlapping;
}

int main() {
    Player bot{89, 469}, opponent{50, 67}, ally{51, 469};
    Map map{{{&bot}, {&opponent}}};
    bot.map = &map;
    assert(!shouldSeparate(&bot) && "an overlapping opponent triggered a sidestep");
    map.players.push_back({&ally});
    assert(shouldSeparate(&bot));
    ally.guid = 90;
    assert(!shouldSeparate(&bot));
    ally.guid = 51;
    ally.moving = true;
    assert(!shouldSeparate(&bot));
    ally.moving = false;
    ally.z += 2.0f;
    assert(!shouldSeparate(&bot));
}
"""
with tempfile.TemporaryDirectory() as temp_dir:
    binary = pathlib.Path(temp_dir) / "combat-separation"
    compiler = sys.argv[2] if len(sys.argv) > 2 else "c++"
    subprocess.run([compiler, "-std=c++20", "-x", "c++", "-", "-o", str(binary)],
                   input=fixture, text=True, check=True)
    subprocess.run([str(binary)], check=True)

print("Arathi Basin production/test split regression passed")
