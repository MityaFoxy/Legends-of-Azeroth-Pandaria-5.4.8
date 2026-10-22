#include "BotLifeAbilityBudget.h"
#include <cassert>
#include <limits>

using namespace BotLife;

int main()
{
    BudgetAbility hit;
    hit.spell = 1;
    hit.verified = true;
    hit.damage = 100;
    hit.manaCost = 10;
    hit.gcdMs = 1500;
    AbilityBudgetInput input{10000, 100, 20, 10, {hit}};
    auto result = EvaluateAbilityBudget(input);
    assert(result.valid && result.casts == 7 && result.abilityDamage == 700);
    assert(result.manaSpent == 70 && result.autoattackDamage == 100);

    input.mana = 40;
    result = EvaluateAbilityBudget(input);
    assert(result.casts == 2 && result.manaSpent == 20);
    input.mana = 19;
    assert(EvaluateAbilityBudget(input).casts == 0);
    input.mana = 100;
    input.abilities[0].castMs = 3000;
    result = EvaluateAbilityBudget(input);
    assert(result.casts == 3 && result.autoattackPausedMs == 9000);
    assert(result.autoattackDamage == 10);
    input.horizonMs = 2999;
    assert(EvaluateAbilityBudget(input).casts == 0);
    input.horizonMs = 3000;
    assert(EvaluateAbilityBudget(input).casts == 1);

    input = {10000, 100, 20, 10, {hit}};
    input.abilities[0].readyInMs = 10000;
    assert(EvaluateAbilityBudget(input).casts == 0);
    input.abilities[0].readyInMs = 9000;
    assert(EvaluateAbilityBudget(input).casts == 1);
    input.abilities[0] = hit;
    input.abilities[0].cooldownMs = 6000;
    assert(EvaluateAbilityBudget(input).casts == 2);

    // Shared cooldown and mana are shared, not counted once per ability.
    input.abilities[0].cooldownGroup = 1;
    input.abilities[0].groupCooldownMs = 6000;
    auto second = input.abilities[0];
    second.spell = 2;
    input.abilities.push_back(second);
    result = EvaluateAbilityBudget(input);
    assert(result.casts == 2 && result.castsByAbility[1] == 0);
    input.abilities[1].readyInMs = 9000;
    assert(EvaluateAbilityBudget(input).casts == 1);
    input.abilities = {hit, hit};
    assert(!EvaluateAbilityBudget(input).valid); // Duplicate rank/action alias.
    input.abilities[1].spell = 2;
    input.mana = 40;
    result = EvaluateAbilityBudget(input);
    assert(result.casts == 2 && result.manaSpent == 20);

    input.abilities = {hit};
    input.abilities[0].verified = false;
    input.abilities[0].damage = std::numeric_limits<double>::quiet_NaN();
    result = EvaluateAbilityBudget(input);
    assert(result.valid && result.casts == 0 && result.autoattackDamage == 100);
    input.abilities[0].verified = true;
    assert(!EvaluateAbilityBudget(input).valid);
    input.abilities = {hit};
    input.abilities[0].gcdMs = 0;
    assert(!EvaluateAbilityBudget(input).valid);
    input.abilities[0] = hit;
    input.abilities[0].manaCost = -1;
    assert(!EvaluateAbilityBudget(input).valid);
    input.abilities = {hit};
    input.horizonMs = 45001;
    assert(!EvaluateAbilityBudget(input).valid);
    input.horizonMs = 0;
    assert(!EvaluateAbilityBudget(input).valid);
    input.horizonMs = 10000;
    input.mana = std::numeric_limits<double>::infinity();
    assert(!EvaluateAbilityBudget(input).valid);
    input.mana = 100;
    input.abilities[0].damage = std::numeric_limits<double>::max();
    result = EvaluateAbilityBudget(input);
    assert(!result.valid && result.abilityDamage == 0);
    input.abilities.clear();
    result = EvaluateAbilityBudget(input);
    assert(result.valid && result.casts == 0 && result.autoattackDamage == 100);

    input.abilities = {hit};
    input.abilities[0].cooldownGroup = 1;
    assert(!EvaluateAbilityBudget(input).valid);
    input.abilities[0] = hit;
    input.abilities[0].castMs = 3000;
    input.abilities[0].cooldownMs = 6000;
    // Cooldown starts at completion: 0..3 then 9..12, not 0..3 then 6..9.
    assert(EvaluateAbilityBudget(input).casts == 1);
    input.abilities[0].readyInMs = std::numeric_limits<uint32_t>::max();
    assert(EvaluateAbilityBudget(input).casts == 0);
    input.abilities.assign(33, hit);
    assert(!EvaluateAbilityBudget(input).valid);

    // Invariants over varied durations, resource budgets and cast occupancy.
    for (uint32_t horizon = 1; horizon <= 45000; horizon += 499)
        for (uint32_t mana = 0; mana <= 100; mana += 5)
        {
            input = {horizon, double(mana), 20, 10, {hit}};
            input.abilities[0].castMs = horizon % 4001;
            result = EvaluateAbilityBudget(input);
            assert(result.valid && result.casts <= 45);
            assert(result.manaSpent <= (mana > 20 ? mana - 20 : 0));
            assert(result.autoattackPausedMs <= horizon);
            assert(result.abilityDamage == result.casts * 100);
            assert(result.autoattackDamage >= 0);
        }
}
