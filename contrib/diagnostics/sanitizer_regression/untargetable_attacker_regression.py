"""Exercise solo outdoor retreat selection with the production fallback and tick guard."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root, compiler = Path(sys.argv[1]), sys.argv[2]
base = root / "modules/mod_playerbots/src"
source = (base / "strategy/actions/MovementActions.cpp").read_text()
start = source.index("void MovementAction::RetreatFromUntargetableAttackers(")
method = source[start:source.index("\n}", start) + 2]
ticks = (base / "AI/PlayerbotAI.cpp").read_text()
guard = re.search(r'if \(!_currentEngine->DoNextAction\([^;]+?\)\s+MovementAction\(this, "flee"\).RetreatFromUntargetableAttackers\(\);', ticks)[0]

fixture = r'''
#include <cassert>
#include <vector>
#define TC_LOG_DEBUG(...) ((void)0)
constexpr int UNIT_FLAG_NOT_SELECTABLE = 1;
enum BotState { BOT_STATE_COMBAT, BOT_STATE_NON_COMBAT };
struct Creature;
struct Unit {
    bool alive = true;
    Unit* victim = nullptr;
    virtual Creature* ToCreature() { return nullptr; }
    bool IsAlive() const { return alive; }
    Unit* GetVictim() const { return victim; }
};
struct Creature : Unit {
    bool controlled = false, selectable = false;
    float distance = 4;
    Creature* ToCreature() override { return this; }
    bool IsControlledByPlayer() const { return controlled; }
    bool HasUnitFlag(int flag) const { assert(flag == UNIT_FLAG_NOT_SELECTABLE); return !selectable; }
};
struct Map { bool instance = false; bool Instanceable() const { return instance; } };
struct Spline { bool active = false; bool Finalized() const { return !active; } };
struct Player : Unit {
    Map map;
    Spline spline;
    Spline* movespline = &spline;
    bool grouped=false, vehicle=false, transport=false, flying=false, moving=false, casting=false, combat=true;
    std::vector<Unit*> attackers;
    Map* GetMap() { return &map; }
    bool GetGroup() const { return grouped; }
    bool GetVehicle() const { return vehicle; }
    bool GetTransport() const { return transport; }
    bool IsFlying() const { return flying; }
    bool isMoving() const { return moving; }
    bool IsNonMeleeSpellCasted(bool) const { return casting; }
    bool IsInCombat() const { return combat; }
    auto const& getAttackers() const { return attackers; }
    bool GetDistanceOrder(Creature* a, Creature* b) const { return a->distance < b->distance; }
};
struct Engine {
    bool acted = false;
    bool DoNextAction(void*, int, bool) { return acted; }
};
struct PlayerbotAI {
    Player actor;
    Player* bot = &actor;
    Engine engine;
    Engine* _currentEngine = &engine;
    BotState _currentState = BOT_STATE_NON_COMBAT;
    bool master = false;
    Player* GetBot() const { return bot; }
    bool GetMaster() const { return master; }
    void Tick();
};
struct Config { float sightDistance = 75; } config;
auto* sPlayerbotAIConfig = &config;
Creature* fledFrom = nullptr;
struct MovementAction {
    PlayerbotAI* botAI;
    Player* bot;
    MovementAction(PlayerbotAI* ai, char const*) : botAI(ai), bot(ai->GetBot()) {}
    void RetreatFromUntargetableAttackers();
    bool MoveAway(Creature* from, float distance) {
        assert(distance == config.sightDistance);
        fledFrom = from;
        return true;
    }
};
'''
cases = r'''
int main() {
    PlayerbotAI ai;
    Player& bot = ai.actor;
    Creature near, far, stale, dead;
    far.distance = 6;
    near.victim = far.victim = dead.victim = &bot;
    dead.alive = false;
    auto check = [&](Creature* expected) {
        fledFrom = nullptr;
        ai.Tick();
        assert(fledFrom == expected);
    };
    check(nullptr);
    bot.attackers = {&stale, &dead};
    check(nullptr);
    bot.attackers = {&far, &near, &dead, &stale};
    check(&near);
    bot.attackers = {&near, &far};
    check(&near);
    far.selectable = true; check(nullptr); far.selectable = false;
    far.controlled = true; check(nullptr); far.controlled = false;
    Unit pvp; pvp.victim = &bot;
    bot.attackers.push_back(&pvp); check(nullptr); bot.attackers.pop_back();
    bot.victim = &far; check(nullptr); bot.victim = nullptr;
    for (bool* blocked : {&ai.master, &bot.grouped, &bot.map.instance, &bot.vehicle, &bot.transport,
                          &bot.flying, &bot.moving, &bot.spline.active, &bot.casting, &ai.engine.acted}) {
        *blocked = true; check(nullptr); *blocked = false;
    }
    bot.combat = false; check(nullptr); bot.combat = true;
    ai._currentState = BOT_STATE_COMBAT; check(nullptr);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    cpp = directory / "test.cpp"
    cpp.write_text(fixture + method + "\nvoid PlayerbotAI::Tick() { bool minimal=false, min=false;\n" + guard + "\n}\n" + cases)
    binary = directory / "test"
    subprocess.run([compiler, "-std=c++20", "-Wall", "-Wextra", "-Werror", str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
