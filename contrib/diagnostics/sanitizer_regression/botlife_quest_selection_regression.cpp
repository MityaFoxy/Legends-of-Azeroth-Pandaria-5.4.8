#include "BotLifeQuestSelection.h"

#include <cassert>
#include <limits>
#include <vector>

using namespace BotLife;

int main()
{
    std::vector<ScheduledQuestCandidate> candidates{
        {40, QuestPlanStage::Acquire, 1.0},
        {30, QuestPlanStage::Hunt, 100.0},
        {20, QuestPlanStage::TurnIn, 1000.0},
        {10, QuestPlanStage::AwaitCompletion, 0.0},
    };
    assert(SelectScheduledQuest(candidates) == 20); // Finish before hunting or acquiring.

    candidates.erase(candidates.begin() + 2);
    assert(SelectScheduledQuest(candidates) == 30); // Active hunt beats a nearer new quest.
    candidates.erase(candidates.begin() + 1);
    assert(SelectScheduledQuest(candidates) == 10); // Await native completion before acquiring.
    candidates.erase(candidates.begin() + 1);
    assert(SelectScheduledQuest(candidates) == 40);
    assert(!SelectScheduledQuest(candidates, false)); // An unplannable active quest blocks acquisition.

    // Same-stage selection is nearest first, then stable quest-id order.
    candidates = {{9, QuestPlanStage::Acquire, 4.0}, {8, QuestPlanStage::Acquire, 1.0}};
    assert(SelectScheduledQuest(candidates) == 8);
    candidates[0].distanceSquared = 1.0;
    assert(SelectScheduledQuest(candidates) == 8);
    // Active interaction/explore/talk objectives are executable scheduled work, not diagnostic-only.
    candidates = {{5, QuestPlanStage::Interact, 4.0}, {6, QuestPlanStage::Explore, 1.0},
        {7, QuestPlanStage::Talk, 2.0}, {8, QuestPlanStage::Hunt, 100.0}};
    assert(SelectScheduledQuest(candidates) == 6);

    // Invalid, terminal and non-finite candidates are never selected.
    candidates = {
        {1, QuestPlanStage::Rejected, 0.0},
        {2, QuestPlanStage::Done, 0.0},
        {3, QuestPlanStage::Acquire, -1.0},
        {4, QuestPlanStage::Acquire, std::numeric_limits<double>::infinity()},
        {0, QuestPlanStage::TurnIn, 0.0},
    };
    assert(!SelectScheduledQuest(candidates));

    QuestStarterRoute const route{14307, 248221, 1, 0, 1};
    QuestAcquireHistory history;
    uint32_t const cooldown = 300000;
    uint32_t now = std::numeric_limits<uint32_t>::max() - 15000;
    // Productive outings can span a long trip. Small gains accumulate.
    for (auto distances : {std::pair{2287., 1700.}, {1700., 1600.}, {1600., 1594.}, {1594., 1589.}})
        assert(history.BudgetExpired(route, distances.first, distances.second, now++, cooldown) == 0);
    // Returning to the same obstacle after a walk is not new progress.
    assert(history.BudgetExpired(route, 1610, 1595, now++, cooldown) == 0);
    uint32_t delay = history.BudgetExpired(route, 1610, 1588, now, cooldown);
    assert(delay == 3 * cooldown);
    assert(history.Remaining(route, 1590, now + 20000) == delay - 20000); // Clock wrapped.
    assert(history.Remaining(route, 1579, now + 1) == 0); // Independently moved 10 m closer.
    assert(history.Remaining({14307, 248222, 1, 0, 1}, 1590, now) == 0);
    assert(history.Remaining({14307, 248221, 1, 1, 1}, 1590, now) == 0);
    assert(history.Remaining({14307, 248221, 1, 0, 2}, 1590, now) == 0);
    assert(history.Remaining({14308, 248221, 1, 0, 1}, 1590, now) == 0);
    assert(QuestAcquireHistory{}.Remaining(route, 1590, now) == 0); // Another bot.
    for (uint32_t periods : {6u, 12u, 12u})
    {
        assert(history.Remaining(route, 1590, now + delay - 1) == 1);
        now += delay;
        assert(!history.Remaining(route, 1590, now));
        delay = history.BudgetExpired(route, 1590, 1590, now, cooldown);
        assert(delay == periods * cooldown);
    }
    // A genuinely better attempt cancels the history of stalls.
    assert(history.BudgetExpired(route, 1570, 1500, ++now, cooldown) == 0);
    assert(history.BudgetExpired(route, 1500, 1500, ++now, cooldown) == 0);
    assert(history.BudgetExpired(route, 1500, 1500, ++now, cooldown) == 3 * cooldown);
    history.Accepted(route.quest);
    assert(history.Remaining(route, 1500, now) == 0);

    QuestAcquireHistory failures;
    uint32_t const failure = 100000;
    failures.Failed(77, failure, cooldown);
    assert(failures.Blocked(77, failure));
    assert(failures.Blocked(77, failure + cooldown - 1));
    assert(!failures.Blocked(77, failure + cooldown));
    assert(!failures.Blocked(78, failure));
    failures.Failed(77, failure + cooldown, cooldown); // second consecutive failure: 2x cooldown
    assert(failures.Blocked(77, failure + cooldown + 2 * cooldown - 1));
    assert(!failures.Blocked(77, failure + cooldown + 2 * cooldown));
    failures.Failed(77, failure + 3 * cooldown, cooldown); // third: 4x cooldown
    assert(failures.Blocked(77, failure + 3 * cooldown + 4 * cooldown - 1));
    assert(!failures.Blocked(77, failure + 7 * cooldown));
    failures.Failed(77, failure + 7 * cooldown, cooldown); // fourth: local per-bot denylist
    assert(failures.Blocked(77, failure + 100000000));
    assert(!failures.Blocked(78, failure + 100000000));
    failures.Succeeded(77);
    assert(!failures.Blocked(77, failure));
}
