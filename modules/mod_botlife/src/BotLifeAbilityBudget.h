#ifndef BOTLIFE_ABILITY_BUDGET_H
#define BOTLIFE_ABILITY_BUDGET_H

#include <cstdint>
#include <vector>

namespace BotLife
{
// Pure diagnostic model, not a rotation or authorization to attack.
// Inputs must be verified direct single-target damage AFTER mitigation.
// No proc, crit, pet, DoT, regeneration or refund credit is assumed.
struct BudgetAbility
{
    uint32_t spell = 0;
    bool verified = false;
    double damage = 0, manaCost = 0;
    uint32_t castMs = 0, gcdMs = 0, cooldownMs = 0, readyInMs = 0;
    uint32_t cooldownGroup = 0, groupCooldownMs = 0;
    // Conservative autoattack opportunity lost during a hard cast.
    bool pausesAutoattack = true;
};

struct AbilityBudgetInput
{
    uint32_t horizonMs = 0;
    double mana = 0, manaReserve = 0, autoattackDps = 0;
    // Native priority order supplied by caller, never optimized for ideal DPS.
    std::vector<BudgetAbility> abilities;
};

struct AbilityBudgetResult
{
    bool valid = false;
    char const* reason = "invalid-input";
    double abilityDamage = 0, autoattackDamage = 0, manaSpent = 0;
    uint32_t casts = 0, autoattackPausedMs = 0;
    std::vector<uint32_t> castsByAbility;
};

AbilityBudgetResult EvaluateAbilityBudget(AbilityBudgetInput const& input);
}
#endif
