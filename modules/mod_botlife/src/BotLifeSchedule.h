#ifndef _BOTLIFE_SCHEDULE_H
#define _BOTLIFE_SCHEDULE_H

#include <cstdint>

#include "BotLifeTypes.h"

namespace BotLife
{
struct ScheduleSettings
{
    uint32_t initialSpreadMs = 30000;
    uint32_t questLimit = 1;
    uint32_t outingLimitMs = 30 * 60 * 1000;
    uint32_t questDurationMs = 10 * 60 * 1000;
    uint32_t questMaxDistance = 2000;
    uint32_t questDiscoveryRadius = 500;
    uint32_t townDurationMs = 2 * 60 * 1000;
    uint32_t restDurationMs = 60 * 1000;
    uint32_t durationJitterMs = 15000;
    uint32_t outingCooldownMs = 5 * 60 * 1000;
    uint32_t leisureDurationMs = 2 * 60 * 1000;
    bool walkEnabled = false;
    uint32_t walkDurationMs = 2 * 60 * 1000;
    bool leisureEmote = false;
    bool battlegroundEnabled = false;
    uint32_t battlegroundDurationMs = 10 * 60 * 1000;
    uint32_t battlegroundCooldownMs = 10 * 60 * 1000;
    bool dungeonEnabled = false;
    uint32_t dungeonDurationMs = 10 * 60 * 1000;
    uint32_t dungeonCooldownMs = 10 * 60 * 1000;
};

struct ScheduleNeeds
{
    bool recovery = false;
    bool service = false;
    bool canQuest = true;
    bool canBattleground = true;
    bool canDungeon = true;
};

struct ActivityPlan
{
    ActivityType activity = ActivityType::Free;
    uint32_t durationMs = 1000;
    char const* reason = "initial-delay";
};

// Pure per-bot scheduling policy. It selects work and owns only bounded counters;
// ActivityContext remains responsible for world lifecycle, pause and cancellation.
class LifeSchedule final
{
public:
    LifeSchedule(uint32_t botGuid, ScheduleSettings settings);

    ActivityPlan InitialPlan();
    ActivityPlan Complete(ActivityType activity, ActivityResult result, uint32_t elapsedMs,
        ScheduleNeeds needs = {});

    uint32_t CompletedQuests() const { return _completedQuests; }
    uint32_t OutingElapsedMs() const { return _outingElapsedMs; }
    uint32_t Cycle() const { return _cycle; }
    uint32_t CooldownRemainingMs() const { return _cooldownMs; }
    uint32_t ActivityCooldownRemainingMs(ActivityType activity) const;
    // Stable 0..100 preference derived from GUID; no RNG or world access.
    uint32_t PreferenceFor(ActivityType activity) const;
    uint8_t HistoryLength() const { return _historyCount; }
    ActivityType RecentActivity(uint8_t offset) const;

private:
    static constexpr uint8_t HistoryCapacity = 8;

    ActivityPlan Plan(ActivityType activity, char const* reason);
    uint32_t DurationFor(ActivityType activity) const;
    uint32_t Mix(uint32_t value) const;
    void ResetOuting();
    void Remember(ActivityType activity);
    uint8_t RecentCount(ActivityType activity) const;
    ActivityPlan Choose(ScheduleNeeds needs, bool allowQuest);
    ActivityPlan ChooseWeighted(ScheduleNeeds needs, bool allowQuest);
    ActivityPlan Break(ScheduleNeeds needs, char const* reason);

    uint32_t _botGuid;
    ScheduleSettings _settings;
    uint32_t _completedQuests = 0;
    uint32_t _outingElapsedMs = 0;
    uint32_t _cycle = 0;
    uint32_t _decision = 0;
    uint32_t _cooldownMs = 0, _serviceBackoffMs = 0;
    uint32_t _walkBackoffMs = 0;
    uint32_t _battlegroundBackoffMs = 0, _dungeonBackoffMs = 0;
    bool _lastBreakWalk = false;
    ActivityType _history[HistoryCapacity]{};
    uint8_t _historyCount = 0, _historyNext = 0;
};
}

#endif
