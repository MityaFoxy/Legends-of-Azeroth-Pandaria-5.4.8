#include "BotLifeQuestSelection.h"

#include <algorithm>
#include <cmath>
#include <limits>
#include <tuple>

namespace BotLife
{
namespace
{
constexpr double ApproachProgress = 10.0; // Ignore small movements around the same obstacle.

uint8_t Priority(QuestPlanStage stage)
{
    switch (stage)
    {
        case QuestPlanStage::TurnIn: return 0;
        case QuestPlanStage::Hunt: return 1;
        case QuestPlanStage::AwaitCompletion: return 2;
        case QuestPlanStage::Acquire: return 3;
        case QuestPlanStage::Explore: // Solo QuestRun only.
        case QuestPlanStage::Interact:
        case QuestPlanStage::Rejected:
        case QuestPlanStage::Done:
            return std::numeric_limits<uint8_t>::max();
    }
    return std::numeric_limits<uint8_t>::max();
}
}

uint32_t QuestAcquireHistory::Remaining(QuestStarterRoute const& route, double distance, uint32_t now) const
{
    for (Entry const& entry : _entries)
        if (entry.route == route && distance + ApproachProgress > entry.bestDistance)
        {
            uint32_t const age = now - entry.at;
            return age < entry.delay ? entry.delay - age : 0;
        }
    return 0;
}

uint32_t QuestAcquireHistory::BudgetExpired(QuestStarterRoute const& route, double startDistance,
    double endDistance, uint32_t now, uint32_t outingCooldownMs)
{
    if (!std::isfinite(startDistance) || !std::isfinite(endDistance) || startDistance < 0 || endDistance < 0)
        return 0;
    auto it = std::find_if(_entries.begin(), _entries.end(), [&](Entry const& entry) { return entry.route == route; });
    Entry entry{route, startDistance};
    if (it != _entries.end())
    {
        if (startDistance + ApproachProgress > it->bestDistance)
            entry = *it;
        _entries.erase(it);
    }
    else if (_entries.size() == 32)
        _entries.erase(_entries.begin());

    entry.at = now;
    entry.delay = 0;
    if (endDistance + ApproachProgress <= entry.bestDistance)
    {
        entry.bestDistance = endDistance;
        entry.stalls = 0;
    }
    else if (++entry.stalls >= 2)
    {
        entry.stalls = std::min(entry.stalls, 4u);
        // Two inconclusive outings get a break. Continued stalls wait 3, 6,
        // then 12 outing cooldowns. Ordinary movement closer permits an early retry.
        entry.delay = (3u << (entry.stalls - 2)) * std::clamp(outingCooldownMs, 60000u, 3600000u);
    }
    _entries.push_back(entry);
    return entry.delay;
}

void QuestAcquireHistory::Accepted(uint32_t quest)
{
    std::erase_if(_entries, [quest](Entry const& entry) { return entry.route.quest == quest; });
}

std::optional<uint32_t> SelectScheduledQuest(std::vector<ScheduledQuestCandidate> const& candidates,
    bool allowAcquire)
{
    std::optional<uint32_t> selected;
    auto best = std::tuple{std::numeric_limits<uint8_t>::max(),
        std::numeric_limits<double>::infinity(), std::numeric_limits<uint32_t>::max()};
    for (ScheduledQuestCandidate const& candidate : candidates)
    {
        uint8_t const priority = Priority(candidate.stage);
        if (!candidate.questId || priority == std::numeric_limits<uint8_t>::max() ||
            (!allowAcquire && candidate.stage == QuestPlanStage::Acquire) ||
            !std::isfinite(candidate.distanceSquared) || candidate.distanceSquared < 0.0)
            continue;
        auto const score = std::tuple{priority, candidate.distanceSquared, candidate.questId};
        if (score < best)
        {
            best = score;
            selected = candidate.questId;
        }
    }
    return selected;
}
}
