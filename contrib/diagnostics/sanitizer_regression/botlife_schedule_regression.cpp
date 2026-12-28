#include "BotLifeSchedule.h"
#include <cassert>
#include <limits>
#include <set>
using namespace BotLife;

int main()
{
    ScheduleSettings settings;
    settings.questLimit = 2;
    settings.outingLimitMs = 180000;
    settings.questDurationMs = 120000;
    settings.outingCooldownMs = 300000;
    settings.leisureDurationMs = 120000;
    settings.durationJitterMs = 0;
    LifeSchedule schedule(14, settings);
    auto plan = schedule.InitialPlan();
    assert(plan.activity == ActivityType::Free && plan.durationMs >= 1000);
    plan = schedule.Complete(ActivityType::Free, ActivityResult::Completed, plan.durationMs);
    assert(plan.activity == ActivityType::Quest);
    plan = schedule.Complete(ActivityType::Quest, ActivityResult::Completed, 120000);
    assert(plan.activity == ActivityType::Quest && plan.durationMs == 60000);
    plan = schedule.Complete(ActivityType::Quest, ActivityResult::Completed, 60000);
    assert(plan.activity == ActivityType::Leisure && schedule.CooldownRemainingMs() == 300000);
    assert(schedule.Cycle() == 1 && schedule.CompletedQuests() == 0);
    for (int i = 0; i < 2; ++i)
    {
        plan = schedule.Complete(ActivityType::Leisure, ActivityResult::Completed, plan.durationMs);
        assert(plan.activity == ActivityType::Leisure); // Healthy bots do not skip the break.
    }
    plan = schedule.Complete(ActivityType::Leisure, ActivityResult::Completed, plan.durationMs);
    assert(plan.activity == ActivityType::Quest && !schedule.CooldownRemainingMs());

    LifeSchedule needs(9, settings);
    needs.InitialPlan();
    plan = needs.Complete(ActivityType::Free, ActivityResult::Completed, 1000, {true, true, false});
    assert(plan.activity == ActivityType::Rest); // Recovery before service or questing.
    plan = needs.Complete(ActivityType::Rest, ActivityResult::Completed, 1000, {false, true, false});
    assert(plan.activity == ActivityType::Leisure);
    plan = needs.Complete(ActivityType::Leisure, ActivityResult::Completed, plan.durationMs, {false, true, false});
    assert(plan.activity == ActivityType::Town);
    plan = needs.Complete(ActivityType::Town, ActivityResult::Failed, 1, {false, true, false});
    assert(plan.activity == ActivityType::Leisure);
    plan = needs.Complete(ActivityType::Leisure, ActivityResult::Completed, plan.durationMs, {false, true, false});
    assert(plan.activity == ActivityType::Leisure); // Unavailable repair gets backoff.

    LifeSchedule failed(3, settings);
    failed.InitialPlan();
    failed.Complete(ActivityType::Free, ActivityResult::Completed, 1000);
    plan = failed.Complete(ActivityType::Quest, ActivityResult::Failed, 1);
    assert(plan.activity == ActivityType::Leisure);
    plan = failed.Complete(ActivityType::Leisure, ActivityResult::Failed, 1);
    assert(plan.activity == ActivityType::Free && plan.durationMs >= failed.CooldownRemainingMs());
    plan = failed.Complete(ActivityType::Free, ActivityResult::Completed, 1000);
    assert(plan.activity == ActivityType::Leisure); // Early failure cannot erase cooldown.
    plan = failed.Complete(ActivityType::Leisure, ActivityResult::Completed, std::numeric_limits<uint32_t>::max());
    assert(plan.activity == ActivityType::Quest && !failed.CooldownRemainingMs());

    std::set<uint32_t> starts;
    settings.durationJitterMs = 15000;
    for (uint32_t guid = 1; guid <= 32; ++guid)
    {
        LifeSchedule bot(guid, settings);
        starts.insert(bot.InitialPlan().durationMs);
        auto quest = bot.Complete(ActivityType::Free, ActivityResult::Completed, 1000);
        assert(quest.durationMs >= 105000 && quest.durationMs <= 135000);
        quest = bot.Complete(ActivityType::Quest, ActivityResult::Completed, 179500);
        assert(quest.activity == ActivityType::Quest && quest.durationMs == 500);
    }
    assert(starts.size() > 1);

    settings.walkEnabled = true;
    settings.durationJitterMs = 0;
    LifeSchedule walking(14, settings);
    walking.InitialPlan();
    walking.Complete(ActivityType::Free, ActivityResult::Completed, 1000);
    auto walk = walking.Complete(ActivityType::Quest, ActivityResult::Failed, 1);
    assert(walk.activity == ActivityType::Walk);
    auto cooldown = walking.CooldownRemainingMs();
    auto leisure = walking.Complete(ActivityType::Walk, ActivityResult::Failed, 1000);
    assert(leisure.activity == ActivityType::Leisure);
    assert(walking.CooldownRemainingMs() == cooldown - 1000);
    leisure = walking.Complete(ActivityType::Leisure, ActivityResult::Completed, 1000);
    assert(leisure.activity == ActivityType::Leisure); // Failed walk has independent backoff.

    LifeSchedule unsafeLeisure(14, settings);
    auto alternative = unsafeLeisure.Complete(ActivityType::Leisure, ActivityResult::Failed, 1);
    assert(alternative.activity == ActivityType::Walk); // Unsafe rest falls back to an alternative break.
    alternative = unsafeLeisure.Complete(ActivityType::Walk, ActivityResult::Failed, 1000);
    assert(alternative.activity == ActivityType::Leisure);
    alternative = unsafeLeisure.Complete(ActivityType::Leisure, ActivityResult::Failed, 1);
    assert(alternative.activity == ActivityType::Free);
    LifeSchedule leisureRecovery(14, settings);
    auto recoveryBreak = leisureRecovery.Complete(ActivityType::Leisure, ActivityResult::Failed, 1,
        {true, false, true});
    assert(recoveryBreak.activity == ActivityType::Rest);

    LifeSchedule recovered(14, settings);
    recovered.InitialPlan();
    auto recovery = recovered.Complete(ActivityType::Free, ActivityResult::Completed, 1000, {true, false, false});
    assert(recovery.activity == ActivityType::Rest);
    recovery = recovered.Complete(ActivityType::Rest, ActivityResult::Completed, 1000, {false, true, false});
    assert(recovery.activity == ActivityType::Leisure); // No walk with unrepaired gear.

    {
        ScheduleSettings advanced;
        advanced.initialSpreadMs = 0;
        advanced.durationJitterMs = 0;
        advanced.questLimit = 1;
        advanced.outingLimitMs = 60000;
        advanced.questDurationMs = 60000;
        advanced.outingCooldownMs = 60000;
        advanced.leisureDurationMs = 30000;
        advanced.townDurationMs = 1000;
        advanced.restDurationMs = 1000;
        advanced.battlegroundEnabled = true;
        advanced.battlegroundDurationMs = 60000;
        advanced.battlegroundCooldownMs = 60000;
        advanced.dungeonEnabled = true;
        advanced.dungeonDurationMs = 60000;
        advanced.dungeonCooldownMs = 60000;

        LifeSchedule first(42, advanced), same(42, advanced);
        for (ActivityType activity : {ActivityType::Quest, ActivityType::Leisure,
            ActivityType::Walk, ActivityType::Battleground, ActivityType::Dungeon})
        {
            assert(first.PreferenceFor(activity) <= 100);
            assert(first.PreferenceFor(activity) == same.PreferenceFor(activity));
        }
        std::set<uint32_t> preferences;
        for (uint32_t guid = 1; guid <= 64; ++guid)
            preferences.insert(LifeSchedule(guid, advanced).PreferenceFor(ActivityType::Battleground));
        assert(preferences.size() > 8);
        auto initial = first.InitialPlan();
        assert(initial.activity == ActivityType::Free && initial.durationMs == 1000);
        for (int i = 0; i < 12; ++i)
        {
            auto plan = first.Complete(i % 2 ? ActivityType::Free : ActivityType::Leisure,
                ActivityResult::Completed, 1000);
            assert(plan.activity != ActivityType::Free || plan.reason);
        }
        assert(first.HistoryLength() == 8);
        assert(first.RecentActivity(0) == ActivityType::Free);
        assert(first.RecentActivity(1) == ActivityType::Leisure);
        assert(first.RecentActivity(8) == ActivityType::Free);

        LifeSchedule simulation(42, advanced);
        auto plan = simulation.InitialPlan();
        std::set<ActivityType> chosen;
        for (int i = 0; i < 400; ++i)
        {
            ActivityType const current = plan.activity;
            if (current != ActivityType::Free)
                chosen.insert(current);
            uint32_t elapsed = plan.durationMs;
            if (current == ActivityType::Quest)
                elapsed = std::min<uint32_t>(elapsed, 60000);
            plan = simulation.Complete(current, ActivityResult::Completed, elapsed);
            assert(plan.durationMs >= 1000);
        }
        assert(chosen.count(ActivityType::Quest));
        assert(chosen.count(ActivityType::Leisure));
        assert(chosen.count(ActivityType::Battleground));
        assert(chosen.count(ActivityType::Dungeon));

        ScheduleNeeds noBattleground;
        noBattleground.canBattleground = false;
        LifeSchedule bgFiltered(42, advanced);
        auto bgPlan = bgFiltered.InitialPlan();
        std::set<ActivityType> bgChosen;
        for (int i = 0; i < 200; ++i)
        {
            ActivityType const current = bgPlan.activity;
            if (current != ActivityType::Free)
                bgChosen.insert(current);
            uint32_t elapsed = bgPlan.durationMs;
            if (current == ActivityType::Quest)
                elapsed = std::min<uint32_t>(elapsed, 60000);
            bgPlan = bgFiltered.Complete(current, ActivityResult::Completed, elapsed, noBattleground);
        }
        assert(!bgChosen.count(ActivityType::Battleground));
        assert(bgChosen.count(ActivityType::Leisure));

        ScheduleNeeds noDungeon;
        noDungeon.canDungeon = false;
        LifeSchedule dungeonFiltered(42, advanced);
        auto dungeonPlan = dungeonFiltered.InitialPlan();
        std::set<ActivityType> dungeonChosen;
        for (int i = 0; i < 200; ++i)
        {
            ActivityType const current = dungeonPlan.activity;
            if (current != ActivityType::Free)
                dungeonChosen.insert(current);
            uint32_t elapsed = dungeonPlan.durationMs;
            if (current == ActivityType::Quest)
                elapsed = std::min<uint32_t>(elapsed, 60000);
            dungeonPlan = dungeonFiltered.Complete(current, ActivityResult::Completed, elapsed, noDungeon);
        }
        assert(!dungeonChosen.count(ActivityType::Dungeon));
        assert(dungeonChosen.count(ActivityType::Leisure));

        LifeSchedule failedQueue(7, advanced);
        failedQueue.InitialPlan();
        auto afterFailure = failedQueue.Complete(ActivityType::Battleground, ActivityResult::Failed, 1000);
        assert(failedQueue.ActivityCooldownRemainingMs(ActivityType::Battleground) == 60000);
        assert(afterFailure.activity != ActivityType::Battleground);
        assert(failedQueue.ActivityCooldownRemainingMs(ActivityType::Battleground) == 60000);
        for (uint32_t remaining = failedQueue.ActivityCooldownRemainingMs(ActivityType::Battleground);
            remaining > 0;)
        {
            auto cooldownPlan = failedQueue.Complete(ActivityType::Leisure, ActivityResult::Completed, 10000);
            assert(cooldownPlan.activity != ActivityType::Free);
            uint32_t const next = failedQueue.ActivityCooldownRemainingMs(ActivityType::Battleground);
            assert(next < remaining);
            remaining = next;
        }
        assert(failedQueue.ActivityCooldownRemainingMs(ActivityType::Battleground) == 0);

        LifeSchedule service(42, advanced);
        service.InitialPlan();
        auto servicePlan = service.Complete(ActivityType::Free, ActivityResult::Completed, 1000,
            {false, true, false});
        assert(servicePlan.activity == ActivityType::Town);
        servicePlan = service.Complete(ActivityType::Town, ActivityResult::Failed, 1000,
            {false, true, false});
        assert(servicePlan.activity == ActivityType::Leisure);
        servicePlan = service.Complete(ActivityType::Leisure, ActivityResult::Completed,
            servicePlan.durationMs, {false, true, false});
        assert(servicePlan.activity == ActivityType::Leisure);
        servicePlan = service.Complete(ActivityType::Leisure, ActivityResult::Completed,
            servicePlan.durationMs, {false, true, false});
        assert(servicePlan.activity == ActivityType::Town); // Service retry after backoff.
    }
}
