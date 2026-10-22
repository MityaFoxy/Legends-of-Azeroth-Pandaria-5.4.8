#!/usr/bin/env python3
"""Compile the real forecast adapter against bounded native-data fixtures."""
import ast
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
module = root / "modules/mod_botlife/src"
tree = ast.parse((pathlib.Path(__file__).with_name("botlife_abilities_regression.py")).read_text())
mocks = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
             and any(isinstance(target, ast.Name) and target.id == "mocks" for target in node.targets))
mocks = mocks.replace('#include "BotLifeAbilities.h"', '#include "BotLifeAbilities.h"\n#include "BotLifeAbilityBudget.h"\n#include <algorithm>\n#include <cmath>')
mocks = mocks.replace("struct Effect {", """constexpr uint32 MAX_SPELL_EFFECTS=32, SPELL_EFFECT_WEAPON_PERCENT_DAMAGE=31,
    SPELL_EFFECT_SCHOOL_DAMAGE=2, SPELL_SCHOOL_MASK_NORMAL=1, SPELLMOD_DAMAGE=0, SPELLMOD_BONUS_MULTIPLIER=1,
    SPELLMOD_CASTING_TIME=2, SPELLMOD_COOLDOWN=3,
    SPELL_AURA_MOD_DAMAGE_PERCENT_TAKEN=0, SPELL_AURA_MOD_MELEE_DAMAGE_TAKEN_PCT=1,
    SPELL_AURA_MOD_DAMAGE_PERCENT_DONE=2, SPELL_ATTR4_IGNORE_RESISTANCES=8,
    SPELL_AURA_SCHOOL_ABSORB=3, SPELL_AURA_MANA_SHIELD=4;
using WeaponAttackType=uint32;
struct Effect { int PreviewValue(void*,void*) const { return BasePoints; }""")
mocks = mocks.replace("std::array<Effect,3>", "std::array<Effect,32>")
mocks = mocks.replace("uint32 Id=0,StartRecoveryTime=1500;", "int PreviewPowerCost(void*,uint32) const { return 50; }\n    uint32 Id=0,StartRecoveryTime=1500;")
mocks = mocks.replace("struct Manager {", """struct Bonus { float direct_damage=0.5f; };
struct Manager { Bonus bonus; Bonus const* GetSpellBonusData(uint32) const { return &bonus; }""")
mocks = mocks.replace("struct Player {", """struct Creature {
    bool immune=false, effectImmune=false, absorb=false; uint32 resistance=0;
    bool IsImmunedToSpell(SpellInfo const*,uint32 mask) const { assert(mask==0xffffffffu); return immune; }
    bool IsImmunedToSpellEffect(SpellInfo const*,uint32) const { return effectImmune; }
    bool HasAuraType(uint32) const { return absorb; }
    float GetTotalAuraMultiplierByMiscMask(uint32,uint32) const { return 1; }
    float GetTotalAuraMultiplier(uint32) const { return 1; }
    int SpellBaseDamageBonusTaken(uint32) const { return 0; }
    uint32 GetResistance(uint32) const { return resistance; }
    uint32 GetLevel() const { return 56; }
    uint32 GetSpawnId() const { return 100; }
};
struct Player {
    void CalculateMinMaxDamage(uint32,bool normalized,bool total,float& a,float& b) {
        assert(normalized && total); a=b=100;
    }
    float PreviewSpellMod(uint32,uint32,float value) { return value; }
    uint32 CalcArmorReducedDamage(Creature*,uint32 amount,SpellInfo const* spell,uint32) {
        assert(!spell); return amount/2;
    }
    float GetTotalAuraMultiplierByMiscMask(uint32,uint32) const { return 1; }
    int SpellBaseDamageBonusDone(uint32) const { return 100; }
""")
mocks += """
PlayerbotAI* activeAI=nullptr;
#define GET_PLAYERBOT_AI(bot) activeAI
"""
def body(name):
    return "\n".join(line for line in (module / name).read_text().splitlines() if not line.startswith("#include"))
forecast = body("BotLifeAbilityForecast.cpp")
for forbidden in ("CalcPowerCost(", "CalcValue(", "CalculateDamage(", "CastSpell(", "SetPower(", "SetHealth("):
    assert forbidden not in forecast
tests = r'''
int main() {
    Player bot; Creature enemy;
    SpellInfo child; child.Id=32175;
    child.Effects[0].Effect=SPELL_EFFECT_WEAPON_PERCENT_DAMAGE;
    child.Effects[0].BasePoints=380;
    manager.spells[32175]=child; child.Id=32176; manager.spells[32176]=child;
    assert(BotLife::WeaponDamage(bot,enemy,32175,BASE_ATTACK)==190);
    bot.off=false;
    assert(BotLife::WeaponDamage(bot,enemy,32176,OFF_ATTACK)==0);
    bot.off=true; enemy.immune=true;
    assert(BotLife::WeaponDamage(bot,enemy,32175,BASE_ATTACK)==0);
    enemy.immune=false;
    enemy.effectImmune=true;
    assert(BotLife::WeaponDamage(bot,enemy,32175,BASE_ATTACK)==0);
    enemy.effectImmune=false;
    SpellInfo shock; shock.Id=8042;
    shock.Effects[0].Effect=SPELL_EFFECT_SCHOOL_DAMAGE;
    shock.Effects[0].BasePoints=200;
    assert(BotLife::ShockDamage(bot,enemy,shock)==250);
    enemy.resistance=280;
    assert(BotLife::ShockDamage(bot,enemy,shock)==125);
    enemy.resistance=0; shock.Effects[0].area=true;
    assert(BotLife::ShockDamage(bot,enemy,shock)==0);
    shock.Effects[0].area=false;
    AiObjectContext context; PlayerbotAI ai{&bot,&context}; activeAI=&ai;
    Known known; bot.spells[17364]=&known; bot.spells[8042]=&known;
    context.values["stormstrike"]={17364}; context.values["earth shock"]={8042};
    context.actions={"stormstrike","earth shock"};
    Power power;
    SpellInfo parent; parent.Id=17364; parent.SpellPowers={&power};
    shock.SpellPowers={&power};
    manager.spells[17364]=parent; manager.spells[8042]=shock;
    BotLife::LogAbilityForecast(bot,enemy,50);
    assert(bot.GetPower(POWER_MANA)==800 && bot.cooldown.empty());
    activeAI=nullptr; BotLife::LogAbilityForecast(bot,enemy,50);
}
'''
with tempfile.TemporaryDirectory(prefix="loa-forecast-") as directory:
    cpp = pathlib.Path(directory) / "test.cpp"
    exe = pathlib.Path(directory) / "test"
    cpp.write_text(mocks + body("BotLifeAbilities.cpp") + forecast + tests)
    subprocess.run([sys.argv[2], "-std=c++20", "-Wall", "-Wextra", "-Werror", "-UNDEBUG", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", "-I", str(module), str(cpp),
                    str(module / "BotLifeAbilityCost.cpp"), str(module / "BotLifeAbilityBudget.cpp"),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Native diagnostic ability forecast passed")
