#include "BotLifeAbilityForecast.h"
#include "BotLifeAbilities.h"
#include "BotLifeAbilityBudget.h"
#include "Creature.h"
#include "Player.h"
#include "Playerbots.h"
#include "PlayerbotMgr.h"
#include "PlayerbotAI.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include "Log.h"
#include <algorithm>
#include <cmath>

namespace BotLife
{
namespace
{
double WeaponDamage(Player& bot, Creature& enemy, uint32 id, WeaponAttackType hand)
{
    SpellInfo const* spell = sSpellMgr->GetSpellInfo(id);
    if (!spell || !bot.CanUseAttackType(hand) || !bot.GetWeaponForAttack(hand, true) ||
        (hand == OFF_ATTACK && !bot.CanDualWield()) || enemy.IsImmunedToSpell(spell, 0xffffffffu))
        return 0;
    double percent = 0;
    for (uint32 i = 0; i < MAX_SPELL_EFFECTS; ++i)
    {
        auto const& effect = spell->Effects[i];
        if (effect.IsEffect() && (effect.IsTargetingArea() || enemy.IsImmunedToSpellEffect(spell, i)))
            return 0;
        if (effect.Effect == SPELL_EFFECT_WEAPON_PERCENT_DAMAGE)
            percent += effect.PreviewValue(&bot, &enemy);
    }
    float minimum = 0, maximum = 0;
    bot.CalculateMinMaxDamage(hand, true, true, minimum, maximum);
    double damage = (minimum + maximum) * 0.5 * percent / 100.0;
    if (!std::isfinite(damage) || damage <= 0 || damage > 1e8)
        return 0;
    damage = bot.PreviewSpellMod(id, SPELLMOD_DAMAGE, float(damage));
    if (!std::isfinite(damage) || damage <= 0 || damage > 1e8)
        return 0;
    // Null SpellInfo avoids the mutating armor spell-mod path. Deliberately
    // do not award spell-specific armor penetration in this diagnostic model.
    damage = bot.CalcArmorReducedDamage(&enemy, uint32(std::clamp(damage, 0.0, 1e8)), nullptr, hand);
    damage *= enemy.GetTotalAuraMultiplierByMiscMask(SPELL_AURA_MOD_DAMAGE_PERCENT_TAKEN, SPELL_SCHOOL_MASK_NORMAL);
    damage *= enemy.GetTotalAuraMultiplier(SPELL_AURA_MOD_MELEE_DAMAGE_TAKEN_PCT);
    return damage;
}

double ShockDamage(Player& bot, Creature& enemy, SpellInfo const& spell)
{
    if (enemy.IsImmunedToSpell(&spell, 0xffffffffu))
        return 0;
    double damage = 0;
    for (uint32 i = 0; i < MAX_SPELL_EFFECTS; ++i)
    {
        auto const& effect = spell.Effects[i];
        if (effect.Effect != SPELL_EFFECT_SCHOOL_DAMAGE || effect.IsTargetingArea() ||
            enemy.IsImmunedToSpellEffect(&spell, i))
            continue;
        float coefficient = effect.BonusMultiplier;
        if (auto const* bonus = sSpellMgr->GetSpellBonusData(spell.Id))
            coefficient = bonus->direct_damage < 0 ? 0 :
                (bonus->direct_damage == 0 ? effect.BonusMultiplier : bonus->direct_damage);
        coefficient = bot.PreviewSpellMod(spell.Id, SPELLMOD_BONUS_MULTIPLIER, coefficient * 100) / 100;
        double value = effect.PreviewValue(&bot, &enemy) +
            bot.SpellBaseDamageBonusDone(spell.GetSchoolMask()) * coefficient;
        value *= bot.GetTotalAuraMultiplierByMiscMask(SPELL_AURA_MOD_DAMAGE_PERCENT_DONE, spell.GetSchoolMask());
        value = bot.PreviewSpellMod(spell.Id, SPELLMOD_DAMAGE, float(value));
        value += enemy.SpellBaseDamageBonusTaken(spell.GetSchoolMask()) * coefficient;
        value *= enemy.GetTotalAuraMultiplierByMiscMask(SPELL_AURA_MOD_DAMAGE_PERCENT_TAKEN, spell.GetSchoolMask());
        double const resistance = enemy.GetResistance(spell.GetSchoolMask());
        double const constant = enemy.GetLevel() == 83 ? 510 : enemy.GetLevel() * 5;
        if (!(spell.AttributesEx4 & SPELL_ATTR4_IGNORE_RESISTANCES) && resistance > 0)
            value *= constant / (constant + resistance);
        damage += std::max(0.0, value);
    }
    return damage;
}
}

void LogAbilityForecast(Player& bot, Creature& enemy, float physicalDps)
{
    PlayerbotAI* ai = GET_PLAYERBOT_AI(&bot);
    if (!ai || bot.GetClass() != CLASS_SHAMAN || bot.GetTalentSpecialization() != SPEC_SHAMAN_ENHANCEMENT)
        return;
    AbilityBudgetInput input{45000, double(bot.GetPower(POWER_MANA)),
        double(bot.GetMaxPower(POWER_MANA)) * 0.40, physicalDps, {}};
    auto const snapshots = ReadEnhancementAbilities(*ai);
    bool const absorbs = enemy.HasAuraType(SPELL_AURA_SCHOOL_ABSORB) || enemy.HasAuraType(SPELL_AURA_MANA_SHIELD);
    for (AbilitySnapshot const& snapshot : snapshots)
    {
        // Only deterministic direct single-target defaults. Lava Lash can
        // spread Flame Shock; conditional procs/pets/AoE are explicitly excluded.
        char const* reason = absorbs ? "unmodeled-absorb" : "unsupported-conditional-or-area";
        BudgetAbility ability;
        SpellInfo const* spell = sSpellMgr->GetSpellInfo(snapshot.resolvedId);
        if (!absorbs && (snapshot.baseId == 17364 || snapshot.baseId == 8042) && spell)
        {
            reason = "not-available";
            if (snapshot.active && !snapshot.disabled && !snapshot.passive && snapshot.meleeStrategy &&
                snapshot.actionRegistered && snapshot.weaponReady && snapshot.baseCost.valid)
            {
                ability.spell = spell->Id;
                ability.damage = snapshot.baseId == 17364 ?
                    WeaponDamage(bot, enemy, 32175, BASE_ATTACK) + WeaponDamage(bot, enemy, 32176, OFF_ATTACK) :
                    ShockDamage(bot, enemy, *spell);
                ability.manaCost = spell->PreviewPowerCost(&bot, spell->GetSchoolMask());
                ability.gcdMs = std::max(1500u, snapshot.baseGcdMs);
                float const castTime = bot.PreviewSpellMod(spell->Id, SPELLMOD_CASTING_TIME, float(snapshot.baseCastMs));
                float const recovery = bot.PreviewSpellMod(spell->Id, SPELLMOD_COOLDOWN, float(snapshot.baseRecoveryMs));
                bool const validTiming = std::isfinite(castTime) && std::isfinite(recovery) &&
                    castTime >= 0 && recovery >= 0 && castTime <= 1e7 && recovery <= 1e7;
                if (validTiming)
                {
                    ability.castMs = uint32(std::ceil(castTime));
                    ability.cooldownMs = uint32(std::ceil(recovery));
                }
                ability.readyInMs = snapshot.cooldownMs;
                if (snapshot.baseId == 8042)
                {
                    ability.cooldownGroup = 1;
                    ability.groupCooldownMs = std::max(6000u, ability.cooldownMs);
                }
                ability.verified = validTiming && std::isfinite(ability.damage) && ability.damage > 0 &&
                    ability.manaCost >= 0;
                reason = ability.verified ? "modeled-direct" : "unknown-damage";
                if (ability.verified)
                    input.abilities.push_back(ability);
            }
        }
        TC_LOG_INFO("playerbots.botlife", "BotLife forecast-ability guid={} spawn={} spell={} reason={} damage={} cost={} cooldown={} castMs={} gcdMs={} readyInMs={} diagnosticOnly=true",
            bot.GetGUID().GetCounter(), enemy.GetSpawnId(), snapshot.resolvedId, reason,
            ability.damage, ability.manaCost, ability.cooldownMs, ability.castMs, ability.gcdMs, ability.readyInMs);
    }
    AbilityBudgetResult result = absorbs ? AbilityBudgetResult{} : EvaluateAbilityBudget(input);
    if (absorbs)
        result.reason = "unmodeled-absorb";
    TC_LOG_INFO("playerbots.botlife", "BotLife forecast guid={} spawn={} valid={} reason={} horizon=45000 abilityDamage={} autoattackDamage={} manaSpent={} casts={} diagnosticOnly=true",
        bot.GetGUID().GetCounter(), enemy.GetSpawnId(), result.valid, result.reason,
        result.abilityDamage, result.autoattackDamage, result.manaSpent, result.casts);
}
}
