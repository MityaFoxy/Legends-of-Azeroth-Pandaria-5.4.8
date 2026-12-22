"""Exercise sustained untargetable-hazard escape and bounded combat cleanup."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root, compiler = Path(sys.argv[1]), sys.argv[2]
base = root / "modules/mod_playerbots/src"
movement = (base / "strategy/actions/MovementActions.cpp").read_text()
ai_source = (base / "AI/PlayerbotAI.cpp").read_text()


def extract_function(text, signature):
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 0
    for index in range(brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise RuntimeError(f"unterminated function: {signature}")


helper = extract_function(movement, "Creature* FindNearestUntargetableHazard(")
retreat = extract_function(movement, "bool MovementAction::RetreatFromUntargetableAttackers(")
elapsed = extract_function(ai_source, "uint32 PlayerbotAI::GetUntargetableCombatHazardElapsedMs() const")
handle = extract_function(ai_source, "bool PlayerbotAI::HandleUntargetableCombat()")

constants = []
for name, value in re.findall(r"constexpr uint32 (UntargetableCombatTimeoutMs|StaleCombatGraceMs) = (\d+);", ai_source):
    constants.append(f"constexpr uint32 {name} = {value};")
assert len(constants) == 2, "expected combat timeout constants"
assert re.search(
    r"if \(_currentState == BOT_STATE_NON_COMBAT && bot->IsInCombat\(\) && !minimal && HandleUntargetableCombat\(\)\)\s+return;",
    ai_source), "DoNextAction must handle untargetable combat independently of base action result"

fixture = r'''
#include <cassert>
#include <cstdint>
#include <list>
#include <vector>
#define TC_LOG_DEBUG(...) ((void)0)
#define TC_LOG_INFO(...) ((void)0)
using uint32 = uint32_t;
constexpr int UNIT_FLAG_NOT_SELECTABLE = 1;
enum BotState { BOT_STATE_COMBAT = 0, BOT_STATE_NON_COMBAT = 1 };
uint32 g_now = 0;
inline uint32 getMSTime() { return g_now; }
inline uint32 getMSTimeDiff(uint32 oldTime, uint32 newTime) { return newTime - oldTime; }
struct TestGuid {
    uint32 value = 1;
    uint32 GetCounter() const { return value; }
};
struct Creature;
struct Unit {
    bool alive = true, inWorld = true, hostile = true;
    int map = 1;
    Unit* victim = nullptr;
    float distance = 0;
    TestGuid guid;
    virtual ~Unit() = default;
    virtual Creature* ToCreature() { return nullptr; }
    bool IsAlive() const { return alive; }
    bool IsInWorld() const { return inWorld; }
    int GetMapId() const { return map; }
    Unit* GetVictim() const { return victim; }
    bool IsHostileTo(Unit const*) const { return hostile; }
    bool IsFriendlyTo(Unit const*) const { return !hostile; }
    TestGuid GetGUID() const { return guid; }
};
struct Creature : Unit {
    bool controlled = false, selectable = false;
    Creature* ToCreature() override { return this; }
    bool IsControlledByPlayer() const { return controlled; }
    bool HasUnitFlag(int flag) const { assert(flag == UNIT_FLAG_NOT_SELECTABLE); return !selectable; }
    int GetEntry() const { return 41730; }
};
struct Map {
    bool instance = false;
    bool Instanceable() const { return instance; }
};
struct Spline {
    bool active = false;
    bool Finalized() const { return !active; }
};
struct Player : Unit {
    Map map;
    Spline spline;
    Spline* movespline = &spline;
    bool grouped = false, vehicle = false, transport = false, flying = false, moving = false;
    bool casting = false, combat = true, interrupted = false, combatStopped = false;
    std::vector<Unit*> attackers;
    Map* GetMap() { return &map; }
    bool GetGroup() const { return grouped; }
    bool GetVehicle() const { return vehicle; }
    bool GetTransport() const { return transport; }
    bool IsFlying() const { return flying; }
    bool isMoving() const { return moving; }
    bool IsNonMeleeSpellCasted(bool) const { return casting; }
    void InterruptNonMeleeSpells(bool) { interrupted = true; casting = false; }
    bool IsInCombat() const { return combat; }
    void CombatStopWithPets(bool) { combatStopped = true; combat = false; }
    auto const& getAttackers() const { return attackers; }
    bool GetDistanceOrder(Creature* a, Creature* b) const { return a->distance < b->distance; }
};
inline std::vector<Unit*> g_nearby;
namespace Trinity {
struct AnyUnfriendlyUnitInObjectRangeCheck {
    AnyUnfriendlyUnitInObjectRangeCheck(Player const*, Player const*, float) {}
};
template <typename Check>
struct UnitListSearcher {
    std::list<Unit*>* out;
    UnitListSearcher(Player const*, std::list<Unit*>& targets, Check const&) : out(&targets) {}
};
}
namespace Cell {
template <typename Searcher>
void VisitAllObjects(Player*, Searcher& searcher, float)
{
    for (Unit* unit : g_nearby)
        searcher.out->push_back(unit);
}
}
struct Config {
    float sightDistance = 75;
    uint32 globalCoolDown = 1500;
} config;
auto* sPlayerbotAIConfig = &config;
Creature* fledFrom = nullptr;
int moveCalls = 0;
struct PlayerbotAI {
    Player actor;
    Player* bot = &actor;
    BotState _currentState = BOT_STATE_NON_COMBAT;
    bool master = false;
    Player* GetMaster() { return master ? &actor : nullptr; }
    bool _untargetableCombatHazard = false;
    uint32 _untargetableCombatHazardSince = 0;
    uint32 _staleUntargetableCombatSince = 0;
    uint32 nextAICheckDelay = 0;
    void SetUntargetableCombatHazard(bool value) { _untargetableCombatHazard = value; }
    void SetNextCheckDelay(uint32 delay) { nextAICheckDelay = delay; }
    bool HasUntargetableCombatHazard() const { return _untargetableCombatHazard; }
    uint32 GetUntargetableCombatHazardElapsedMs() const;
    bool HandleUntargetableCombat();
};
struct MovementAction {
    PlayerbotAI* botAI;
    Player* bot;
    MovementAction(PlayerbotAI* ai, char const*) : botAI(ai), bot(ai->bot) {}
    bool RetreatFromUntargetableAttackers();
    bool MoveAway(Creature* from, float distance)
    {
        assert(distance == config.sightDistance);
        fledFrom = from;
        ++moveCalls;
        return true;
    }
};
'''

cases = r'''
int main() {
    PlayerbotAI ai;
    Player& bot = ai.actor;
    Creature targetable, nearHazard, farHazard, deadHazard;
    farHazard.distance = 8;
    targetable.victim = nearHazard.victim = farHazard.victim = deadHazard.victim = &bot;
    targetable.selectable = true;
    deadHazard.alive = false;

    auto retreat = [&]() { return MovementAction(&ai, "flee").RetreatFromUntargetableAttackers(); };
    auto clear = [&]() {
        g_nearby.clear();
        bot.attackers.clear();
        bot.moving = bot.casting = bot.combat = false;
        bot.victim = nullptr;
        bot.interrupted = bot.combatStopped = false;
        bot.grouped = bot.vehicle = bot.transport = bot.flying = false;
        bot.map.instance = false;
        bot.movespline->active = false;
        bot.spline.active = false;
        ai.master = false;
        ai._currentState = BOT_STATE_NON_COMBAT;
        ai._untargetableCombatHazard = false;
        ai._untargetableCombatHazardSince = ai._staleUntargetableCombatSince = ai.nextAICheckDelay = 0;
        fledFrom = nullptr;
        moveCalls = 0;
        g_now = 0;
    };

    clear();
    bot.combat = true;
    assert(!retreat() && fledFrom == nullptr && !ai.HasUntargetableCombatHazard());

    clear();
    bot.combat = true;
    bot.attackers = { &targetable };
    assert(!retreat() && fledFrom == nullptr);

    clear();
    bot.combat = true;
    bot.attackers = { &farHazard, &nearHazard, &deadHazard };
    assert(retreat() && fledFrom == &nearHazard && moveCalls == 1 && ai.HasUntargetableCombatHazard());

    clear();
    bot.combat = true;
    g_nearby = { &farHazard, &nearHazard };
    assert(retreat() && fledFrom == &nearHazard && moveCalls == 1);

    clear();
    bot.combat = true;
    bot.attackers = { &nearHazard };
    bot.moving = true;
    assert(retreat() && moveCalls == 0 && ai.HasUntargetableCombatHazard());
    bot.moving = false;
    bot.casting = true;
    assert(retreat() && bot.interrupted && moveCalls == 1);

    for (bool* blocked : { &ai.master, &bot.grouped, &bot.map.instance, &bot.vehicle, &bot.transport,
                           &bot.flying }) {
        clear();
        bot.combat = true;
        bot.attackers = { &nearHazard };
        *blocked = true;
        assert(!retreat() && fledFrom == nullptr && !ai.HasUntargetableCombatHazard());
    }
    clear();
    bot.combat = true;
    bot.victim = &nearHazard;
    bot.attackers = { &nearHazard };
    assert(!retreat() && fledFrom == nullptr);

    clear();
    bot.alive = false;
    bot.attackers = { &nearHazard };
    assert(!retreat());
    bot.alive = true;

    clear();
    bot.combat = true;
    bot.attackers = { &nearHazard };
    g_now = 1000;
    assert(ai.HandleUntargetableCombat());
    assert(ai.HasUntargetableCombatHazard() && fledFrom == &nearHazard && ai.nextAICheckDelay == 1500);
    assert(ai.GetUntargetableCombatHazardElapsedMs() == 0);
    bot.moving = true;
    g_now = 1000 + 44999;
    assert(ai.HandleUntargetableCombat() && !bot.combatStopped);
    g_now = 1000 + 45000;
    assert(ai.HandleUntargetableCombat() && bot.combatStopped);
    assert(!ai.HasUntargetableCombatHazard() && !bot.combat);
    g_now += 1;
    assert(!ai.HandleUntargetableCombat());

    clear();
    bot.combat = true;
    g_now = 2000;
    assert(!ai.HandleUntargetableCombat());
    assert(ai.nextAICheckDelay == 0 && !bot.combatStopped);
    g_now = 2000 + 4999;
    assert(!ai.HandleUntargetableCombat() && !bot.combatStopped);
    g_now = 2000 + 5000;
    assert(ai.HandleUntargetableCombat() && bot.combatStopped && ai.nextAICheckDelay == 1500);

    clear();
    bot.combat = true;
    bot.attackers = { &targetable };
    g_now = 1000;
    assert(!ai.HandleUntargetableCombat());
    g_now = 1000 + 99999;
    assert(!ai.HandleUntargetableCombat() && !bot.combatStopped);

    clear();
    bot.combat = true;
    targetable.victim = nullptr;
    bot.attackers = { &targetable };
    g_now = 3000;
    assert(!ai.HandleUntargetableCombat());
    g_now = 3000 + 5000;
    assert(ai.HandleUntargetableCombat() && bot.combatStopped);
    targetable.victim = &bot;

    clear();
    bot.combat = true;
    bot.attackers = { &nearHazard };
    ai._currentState = BOT_STATE_COMBAT;
    assert(!ai.HandleUntargetableCombat() && !ai.HasUntargetableCombatHazard());

    clear();
    bot.combat = true;
    bot.attackers = { &nearHazard };
    ai.master = true;
    assert(!ai.HandleUntargetableCombat() && !ai.HasUntargetableCombatHazard());

    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    cpp = directory / "test.cpp"
    source = "\n".join([fixture, *constants, helper, retreat, elapsed, handle, cases])
    cpp.write_text(source)
    binary = directory / "test"
    subprocess.run([compiler, "-std=c++20", "-Wall", "-Wextra", "-Werror", str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
