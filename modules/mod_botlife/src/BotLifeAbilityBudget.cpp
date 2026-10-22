#include "BotLifeAbilityBudget.h"
#include <algorithm>
#include <cmath>
#include <map>
#include <set>

namespace BotLife
{
AbilityBudgetResult EvaluateAbilityBudget(AbilityBudgetInput const& input)
{
    AbilityBudgetResult result;
    auto finiteNonnegative = [](double value) { return std::isfinite(value) && value >= 0; };
    // Hard bounds also protect accidental zero-time loops and huge snapshots.
    if (!input.horizonMs || input.horizonMs > 45000 || input.abilities.size() > 32 ||
        !finiteNonnegative(input.mana) || !finiteNonnegative(input.manaReserve) ||
        !finiteNonnegative(input.autoattackDps))
        return result;

    std::set<uint32_t> spells;
    std::vector<uint64_t> ready;
    std::map<uint32_t, uint64_t> groups;
    for (BudgetAbility const& ability : input.abilities)
    {
        ready.push_back(ability.readyInMs);
        if (!ability.verified)
            continue; // Unknown inputs cannot contribute damage.
        if (!ability.spell || !spells.insert(ability.spell).second ||
            !finiteNonnegative(ability.damage) || !finiteNonnegative(ability.manaCost) ||
            !ability.damage || std::max(ability.castMs, ability.gcdMs) < 1000 ||
            (ability.cooldownGroup == 0) != (ability.groupCooldownMs == 0))
            return result;
        // The snapshot adapter must include any existing shared cooldown in
        // readyInMs for every group member. Propagate defensively as well.
        if (ability.cooldownGroup)
            groups[ability.cooldownGroup] = std::max(groups[ability.cooldownGroup], ready.back());
    }

    result.castsByAbility.resize(input.abilities.size());
    double remaining = input.mana;
    uint64_t now = 0;
    while (now < input.horizonMs)
    {
        size_t selected = input.abilities.size();
        uint64_t next = input.horizonMs;
        for (size_t i = 0; i < input.abilities.size(); ++i)
        {
            BudgetAbility const& ability = input.abilities[i];
            if (!ability.verified || ability.manaCost > std::max(0.0, remaining - input.manaReserve))
                continue;
            uint64_t const available = std::max(ready[i],
                ability.cooldownGroup ? groups[ability.cooldownGroup] : uint64_t(0));
            uint64_t const start = std::max(now, available);
            // Damage lands at cast completion; instant casts at the horizon
            // are excluded. No partial cast contributes damage.
            if (start >= input.horizonMs || start + ability.castMs > input.horizonMs)
                continue;
            if (available <= now)
            {
                selected = i;
                break;
            }
            next = std::min(next, available);
        }
        if (selected == input.abilities.size())
        {
            now = next;
            continue;
        }
        BudgetAbility const& ability = input.abilities[selected];
        remaining -= ability.manaCost;
        result.manaSpent += ability.manaCost;
        result.abilityDamage += ability.damage;
        ++result.casts;
        ++result.castsByAbility[selected];
        if (ability.pausesAutoattack)
            result.autoattackPausedMs += ability.castMs;
        uint64_t const completed = now + ability.castMs;
        ready[selected] = completed + ability.cooldownMs;
        if (ability.cooldownGroup)
            groups[ability.cooldownGroup] = completed + ability.groupCooldownMs;
        now += std::max(ability.castMs, ability.gcdMs);
    }
    result.autoattackDamage = input.autoattackDps *
        (input.horizonMs - result.autoattackPausedMs) / 1000.0;
    if (!std::isfinite(result.abilityDamage) || !std::isfinite(result.autoattackDamage) ||
        !std::isfinite(result.manaSpent))
        return {}; // Never expose a partially valid estimate on overflow.
    result.valid = true;
    result.reason = result.casts ? "budgeted" : "autoattack-only";
    return result;
}
}
