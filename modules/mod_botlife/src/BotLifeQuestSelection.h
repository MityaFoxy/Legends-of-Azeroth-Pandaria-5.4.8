#ifndef _BOTLIFE_QUEST_SELECTION_H
#define _BOTLIFE_QUEST_SELECTION_H

#include "BotLifeQuestPlan.h"

#include <cstdint>
#include <optional>
#include <vector>

namespace BotLife
{
// A retry concerns this character's approach to a particular quest starter.
struct QuestStarterRoute
{
    uint32_t quest, spawn, map, instance, phase;
    bool operator==(QuestStarterRoute const&) const = default;
};

class QuestAcquireHistory
{
public:
    uint32_t Remaining(QuestStarterRoute const& route, double distance, uint32_t now) const;
    uint32_t BudgetExpired(QuestStarterRoute const& route, double startDistance, double endDistance,
        uint32_t now, uint32_t outingCooldownMs);
    void Accepted(uint32_t quest);

private:
    struct Entry
    {
        QuestStarterRoute route;
        double bestDistance;
        uint32_t stalls = 0, at = 0, delay = 0;
    };
    std::vector<Entry> _entries;
};

struct ScheduledQuestCandidate
{
    uint32_t questId = 0;
    QuestPlanStage stage = QuestPlanStage::Rejected;
    double distanceSquared = 0.0;
};

// Pure deterministic policy. Active work always wins over acquiring a new
// quest; distance and quest id make selection stable within the same stage.
std::optional<uint32_t> SelectScheduledQuest(std::vector<ScheduledQuestCandidate> const& candidates,
    bool allowAcquire = true);
}

#endif
