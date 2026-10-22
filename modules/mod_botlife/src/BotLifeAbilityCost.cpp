#include "BotLifeAbilities.h"
#include <cmath>
#include <limits>

namespace BotLife
{
AbilityBaseCost ReadAbilityBaseCost(std::vector<AbilityPower> const& powers,
    uint32_t createMana, bool drainAll, bool extendedCost)
{
    AbilityBaseCost result;
    result.reason = "unsupported-cost-flags";
    if (drainAll || extendedCost)
        return result;
    // Same automatic row selection as SpellInfo::CalcPowerCost:
    // last unconditional row unless the first matching aura row takes priority.
    for (size_t i = 0; i < powers.size(); ++i)
    {
        if (!powers[i].requiredAura)
            result.selectedPower = int32_t(i);
        else if (powers[i].auraPresent)
        {
            result.selectedPower = int32_t(i);
            break;
        }
    }
    result.reason = "no-applicable-power-row";
    if (result.selectedPower < 0)
        return result; // Missing metadata is not evidence of a free ability.
    AbilityPower const& power = powers[result.selectedPower];
    result.reason = "non-mana-cost";
    if (power.type != 0) // Native POWER_MANA; no signed health-mask shift.
        return result;
    result.reason = "invalid-base-cost";
    if (!std::isfinite(power.percent) || power.percent < 0 ||
        power.flat > uint32_t(std::numeric_limits<int32_t>::max()))
        return result;
    // Preserve native float percentage arithmetic and truncate before adding.
    float const percentageCost = float(createMana) * power.percent / 100.0f;
    if (!std::isfinite(percentageCost) || double(percentageCost) > std::numeric_limits<int32_t>::max())
        return result;
    uint64_t const total = uint64_t(power.flat) + uint32_t(percentageCost);
    if (total > uint64_t(std::numeric_limits<int32_t>::max()))
        return result;
    result.mana = uint32_t(total);
    result.valid = true;
    result.reason = "base-only-unmodified";
    return result;
}
}
