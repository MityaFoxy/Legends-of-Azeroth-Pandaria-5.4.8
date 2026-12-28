#include "BotLifeSchedule.h"

#include <algorithm>
#include <limits>

namespace BotLife
{
namespace
{
constexpr uint32_t MinimumActivityDuration = 1000;

uint32_t SaturatingAdd(uint32_t left, uint32_t right)
{
    uint32_t const available = std::numeric_limits<uint32_t>::max() - left;
    return left + std::min(right, available);
}

uint32_t SaturatingSub(uint32_t value, uint32_t elapsed)
{
    return value - std::min(value, elapsed);
}
}

LifeSchedule::LifeSchedule(uint32_t botGuid, ScheduleSettings settings)
    : _botGuid(botGuid), _settings(settings)
{
    _settings.initialSpreadMs = std::min(_settings.initialSpreadMs, 60u * 60u * 1000u);
    _settings.questLimit = std::clamp(_settings.questLimit, 1u, 20u);
    _settings.outingLimitMs = std::clamp(_settings.outingLimitMs, MinimumActivityDuration, 8u * 60u * 60u * 1000u);
    _settings.questDurationMs = std::clamp(_settings.questDurationMs, MinimumActivityDuration, _settings.outingLimitMs);
    _settings.townDurationMs = std::clamp(_settings.townDurationMs, MinimumActivityDuration, 60u * 60u * 1000u);
    _settings.restDurationMs = std::clamp(_settings.restDurationMs, MinimumActivityDuration, 60u * 60u * 1000u);
    _settings.durationJitterMs = std::min(_settings.durationJitterMs, 30u * 60u * 1000u);
    _settings.outingCooldownMs = std::clamp(_settings.outingCooldownMs, 60000u, 3600000u);
    _settings.leisureDurationMs = std::clamp(_settings.leisureDurationMs, 30000u, 3600000u);
    _settings.walkDurationMs = std::clamp(_settings.walkDurationMs, 30000u, 300000u);
    _settings.battlegroundDurationMs = std::clamp(_settings.battlegroundDurationMs, 30000u, 3600000u);
    _settings.battlegroundCooldownMs = std::clamp(_settings.battlegroundCooldownMs, 60000u, 3600000u);
    _settings.dungeonDurationMs = std::clamp(_settings.dungeonDurationMs, 30000u, 3600000u);
    _settings.dungeonCooldownMs = std::clamp(_settings.dungeonCooldownMs, 60000u, 3600000u);
    _lastBreakWalk = (_botGuid % 2) != 0;
}

ActivityPlan LifeSchedule::InitialPlan()
{
    uint32_t const duration = _settings.initialSpreadMs
        ? Mix(_botGuid ^ 0x9e3779b9u) % (_settings.initialSpreadMs + 1u)
        : 0u;
    ++_decision;
    return { ActivityType::Free, std::max(duration, MinimumActivityDuration), "initial-delay" };
}

ActivityPlan LifeSchedule::Complete(ActivityType activity, ActivityResult result, uint32_t elapsedMs,
    ScheduleNeeds needs)
{
    Remember(activity);
    if (activity != ActivityType::Quest)
    {
        _cooldownMs = SaturatingSub(_cooldownMs, elapsedMs);
        _serviceBackoffMs = SaturatingSub(_serviceBackoffMs, elapsedMs);
        _walkBackoffMs = SaturatingSub(_walkBackoffMs, elapsedMs);
        _battlegroundBackoffMs = SaturatingSub(_battlegroundBackoffMs, elapsedMs);
        _dungeonBackoffMs = SaturatingSub(_dungeonBackoffMs, elapsedMs);
    }

    if (activity == ActivityType::Quest)
    {
        _outingElapsedMs = SaturatingAdd(_outingElapsedMs, elapsedMs);
        if (result == ActivityResult::Completed)
            ++_completedQuests;

        if (result == ActivityResult::Failed || _completedQuests >= _settings.questLimit ||
            _outingElapsedMs >= _settings.outingLimitMs || needs.recovery || needs.service || !needs.canQuest)
        {
            char const* reason = result == ActivityResult::Failed ? "quest-failed" :
                _completedQuests >= _settings.questLimit ? "quest-limit" :
                _outingElapsedMs >= _settings.outingLimitMs ? "outing-time-limit" : "needs-changed";
            _cooldownMs = _settings.outingCooldownMs;
            ResetOuting();
            ActivityPlan plan = Choose(needs, false);
            plan.reason = reason;
            return plan;
        }
        return Plan(ActivityType::Quest, "continue-outing");
    }

    bool const extended = _settings.battlegroundEnabled || _settings.dungeonEnabled;
    switch (activity)
    {
        case ActivityType::Free:
            return Choose(needs, true);
        case ActivityType::Town:
            if (result == ActivityResult::Failed)
                _serviceBackoffMs = _settings.outingCooldownMs;
            if (needs.recovery)
                return Plan(ActivityType::Rest, "recovery-needed");
            if (extended)
                return Choose(needs, true);
            return Break(needs, "service-break");
        case ActivityType::Rest:
            if (extended)
                return Choose(needs, true);
            return Break(needs, "recovery-break");
        case ActivityType::Walk:
            _walkBackoffMs = _settings.outingCooldownMs;
            if (needs.recovery)
                return Plan(ActivityType::Rest, "recovery-needed");
            if (extended)
                return Choose(needs, true);
            _lastBreakWalk = true;
            return Plan(ActivityType::Leisure,
                result == ActivityResult::Failed ? "walk-failed" : "walk-completed");
        case ActivityType::Leisure:
            if (needs.recovery)
                return Plan(ActivityType::Rest, "recovery-needed");
            if (result == ActivityResult::Failed)
            {
                if (_settings.walkEnabled && needs.canQuest && !needs.service && !_walkBackoffMs)
                    return Plan(ActivityType::Walk, "leisure-unavailable");
                return Plan(ActivityType::Free, "leisure-unavailable");
            }
            return Choose(needs, true);
        case ActivityType::Battleground:
        case ActivityType::Dungeon:
        {
            uint32_t const cooldown = activity == ActivityType::Battleground
                ? _settings.battlegroundCooldownMs : _settings.dungeonCooldownMs;
            uint32_t& backoff = activity == ActivityType::Battleground
                ? _battlegroundBackoffMs : _dungeonBackoffMs;
            backoff = std::max(backoff, cooldown);
            if (needs.recovery)
                return Plan(ActivityType::Rest, "recovery-needed");
            return Choose(needs, true);
        }
        case ActivityType::Quest:
            break;
    }

    return Plan(ActivityType::Free, "invalid-activity");
}

ActivityPlan LifeSchedule::Choose(ScheduleNeeds needs, bool allowQuest)
{
    if (needs.recovery)
        return Plan(ActivityType::Rest, "recovery-needed");
    if (needs.service && !_serviceBackoffMs)
        return Plan(ActivityType::Town, "service-needed");
    if (_settings.battlegroundEnabled || _settings.dungeonEnabled)
        return ChooseWeighted(needs, allowQuest);
    if (!allowQuest || _cooldownMs || !needs.canQuest)
        return Break(needs, _cooldownMs ? "outing-cooldown" : "quest-unavailable");
    return Plan(ActivityType::Quest, "outing-start");
}

ActivityPlan LifeSchedule::ChooseWeighted(ScheduleNeeds needs, bool allowQuest)
{
    struct Candidate
    {
        ActivityType activity;
        uint32_t weight;
    };
    Candidate candidates[5]{};
    uint8_t count = 0;

    auto add = [&](ActivityType activity)
    {
        uint32_t weight = 20u + PreferenceFor(activity);
        if (activity == ActivityType::Quest)
            weight += 40u;
        else if (activity == ActivityType::Leisure)
            weight += 5u;

        uint8_t const recent = RecentCount(activity);
        uint32_t const penalty = std::min<uint32_t>(weight - 1u, uint32_t(recent) * 30u);
        weight -= penalty;
        if (!recent)
            weight += 15u; // Anti-starvation: recently absent activities get a modest lift.
        candidates[count++] = { activity, weight };
    };

    if (allowQuest && needs.canQuest && !needs.service && !_cooldownMs)
        add(ActivityType::Quest);
    add(ActivityType::Leisure);
    if (_settings.walkEnabled && needs.canQuest && !needs.service && !_walkBackoffMs)
        add(ActivityType::Walk);
    if (_settings.battlegroundEnabled && needs.canBattleground && needs.canQuest &&
        !needs.service && !_battlegroundBackoffMs)
        add(ActivityType::Battleground);
    if (_settings.dungeonEnabled && needs.canDungeon && needs.canQuest &&
        !needs.service && !_dungeonBackoffMs)
        add(ActivityType::Dungeon);

    uint32_t total = 0;
    for (uint8_t i = 0; i < count; ++i)
        total += candidates[i].weight;
    if (!total)
        return Plan(ActivityType::Leisure, "break-choice");

    uint32_t const seed = uint32_t(_decision) * 0x9e3779b9u ^
        uint32_t(_cycle) * 0x85ebca6bu ^
        (needs.canQuest ? 0x11u : 0u) ^ (needs.service ? 0x22u : 0u) ^
        (needs.recovery ? 0x44u : 0u);
    uint32_t roll = Mix(seed) % total;
    ActivityType chosen = ActivityType::Leisure;
    for (uint8_t i = 0; i < count; ++i)
    {
        if (roll < candidates[i].weight)
        {
            chosen = candidates[i].activity;
            break;
        }
        roll -= candidates[i].weight;
    }
    return Plan(chosen, chosen == ActivityType::Quest ? "outing-start" : "break-choice");
}

ActivityPlan LifeSchedule::Break(ScheduleNeeds needs, char const* reason)
{
    bool const walk = _settings.walkEnabled && needs.canQuest && !needs.recovery &&
        !needs.service && !_walkBackoffMs && !_lastBreakWalk;
    _lastBreakWalk = walk;
    return Plan(walk ? ActivityType::Walk : ActivityType::Leisure, reason);
}

ActivityPlan LifeSchedule::Plan(ActivityType activity, char const* reason)
{
    ActivityPlan const plan{ activity, DurationFor(activity), reason };
    ++_decision;
    return plan;
}

uint32_t LifeSchedule::DurationFor(ActivityType activity) const
{
    uint32_t base = MinimumActivityDuration;
    switch (activity)
    {
        case ActivityType::Free:
            base = std::max({_settings.leisureDurationMs, _cooldownMs, _serviceBackoffMs});
            break;
        case ActivityType::Quest:
            base = _settings.questDurationMs;
            break;
        case ActivityType::Town:
            base = _settings.townDurationMs;
            break;
        case ActivityType::Rest:
            base = _settings.restDurationMs;
            break;
        case ActivityType::Leisure:
            base = _settings.leisureDurationMs;
            break;
        case ActivityType::Walk:
            base = _settings.walkDurationMs;
            break;
        case ActivityType::Battleground:
            base = _settings.battlegroundDurationMs;
            break;
        case ActivityType::Dungeon:
            base = _settings.dungeonDurationMs;
            break;
    }

    uint32_t const jitter = std::min(_settings.durationJitterMs, base - MinimumActivityDuration);
    uint64_t const width = uint64_t(jitter) * 2u + 1u;
    int64_t const offset = int64_t(Mix(uint32_t(activity) ^ (_cycle * 0x85ebca6bu) ^ _decision) % width) - jitter;
    uint32_t duration = uint32_t(int64_t(base) + offset);
    if (activity == ActivityType::Quest)
        duration = std::min(duration, _settings.outingLimitMs - std::min(_outingElapsedMs, _settings.outingLimitMs));
    if (activity == ActivityType::Free)
        duration = std::max(duration, _cooldownMs); // Jitter cannot shorten a hard cooldown.
    return duration;
}

uint32_t LifeSchedule::Mix(uint32_t value) const
{
    value ^= _botGuid + 0x9e3779b9u + (value << 6) + (value >> 2);
    value ^= value >> 16;
    value *= 0x7feb352du;
    value ^= value >> 15;
    value *= 0x846ca68bu;
    value ^= value >> 16;
    return value;
}

uint32_t LifeSchedule::PreferenceFor(ActivityType activity) const
{
    uint32_t const salt = uint32_t(activity) * 0x9e3779b9u ^ 0x5bd1e995u;
    return Mix(_botGuid ^ salt) % 101u;
}

uint32_t LifeSchedule::ActivityCooldownRemainingMs(ActivityType activity) const
{
    switch (activity)
    {
        case ActivityType::Quest: return _cooldownMs;
        case ActivityType::Town: return _serviceBackoffMs;
        case ActivityType::Walk: return _walkBackoffMs;
        case ActivityType::Battleground: return _battlegroundBackoffMs;
        case ActivityType::Dungeon: return _dungeonBackoffMs;
        default: return 0;
    }
}

void LifeSchedule::Remember(ActivityType activity)
{
    if (_historyCount < HistoryCapacity)
        ++_historyCount;
    _history[_historyNext] = activity;
    _historyNext = uint8_t((_historyNext + 1u) % HistoryCapacity);
}

uint8_t LifeSchedule::RecentCount(ActivityType activity) const
{
    uint8_t count = 0;
    for (uint8_t i = 0; i < _historyCount; ++i)
        if (_history[i] == activity)
            ++count;
    return count;
}

ActivityType LifeSchedule::RecentActivity(uint8_t offset) const
{
    if (offset >= _historyCount)
        return ActivityType::Free;
    uint8_t const index = uint8_t((_historyNext + HistoryCapacity - 1u - offset) % HistoryCapacity);
    return _history[index];
}

void LifeSchedule::ResetOuting()
{
    _completedQuests = 0;
    _outingElapsedMs = 0;
    ++_cycle;
}
}
