#include "BotLifeQuestExecutor.h"
#include "BotLifeMovement.h"
#include "BotLifeQuestData.h"
#include "BotLifeQuestHunt.h"
#include "BotLifeQuestInteraction.h"
#include "BotLifeQuestLoot.h"
#include "BotLifeQuestObject.h"
#include "BotLifeQuestTurnIn.h"
#include "BotLifePreparation.h"
#include "BotLifeProvisioning.h"
#include "BotLifeRouteClearance.h"
#include "BotLifeAbilities.h"

#include "Creature.h"
#include "DBCStores.h"
#include "Log.h"
#include "Map.h"
#include "MoveSpline.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "PlayerAreaTrigger.h"
#include "PlayerbotAI.h"
#include "Timer.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

namespace BotLife
{
namespace
{
std::optional<QuestSpawn> NearestObjectiveCandidate(QuestPlanData const& data, QuestPlan const& plan,
    QuestPlayerSnapshot const& player, QuestObjectiveKind kind, std::unordered_set<uint32_t> const& excluded)
{
    std::optional<QuestSpawn> best;
    double bestDistance = std::numeric_limits<double>::infinity();
    size_t const count = std::min(data.objectives.size(), plan.objectives.size());
    for (size_t i = 0; i < count; ++i)
    {
        if (data.objectives[i].kind != kind || !plan.objectives[i].remaining)
            continue;
        auto candidate = FindNearestQuestSpawn(data.objectives[i].candidates, player, &excluded);
        if (!candidate)
            continue;
        double const dx = double(candidate->x) - player.x;
        double const dy = double(candidate->y) - player.y;
        double const dz = double(candidate->z) - player.z;
        double const distance = dx * dx + dy * dy + dz * dz;
        if (!std::isfinite(distance))
            continue;
        if (distance < bestDistance || (distance == bestDistance && best && candidate->guid < best->guid))
        {
            best = candidate;
            bestDistance = distance;
        }
    }
    return best;
}

Creature* FindTalkTarget(Player& bot, QuestSpawn const& target)
{
    if (!bot.IsInWorld() || bot.IsDuringRemoveFromWorld() || target.mapId != bot.GetMapId() ||
        !(target.phaseMask & bot.GetPhaseMask()))
        return nullptr;
    Map* map = bot.GetMap();
    if (!map)
        return nullptr;
    Creature* npc = map->GetCreatureBySpawnId(target.guid);
    if (!npc || !npc->IsInWorld() || !npc->IsAlive() || npc->IsInCombat() ||
        npc->GetEntry() != target.entry || npc->GetMap() != map ||
        !(npc->GetPhaseMask() & bot.GetPhaseMask()) || npc->IsHostileTo(&bot) ||
        !bot.CanSeeOrDetect(npc))
        return nullptr;
    return npc;
}

char const* QuestTalkApproachRejection(Player& bot, QuestSpawn const& target)
{
    Creature* npc = FindTalkTarget(bot, target);
    if (!npc)
        return "talk-target-unavailable";
    if (!bot.IsWithinDistInMap(npc, INTERACTION_DISTANCE))
        return "talk-out-of-range";
    if (!bot.IsWithinLOSInMap(npc))
        return "talk-line-of-sight-blocked";
    return nullptr;
}

char const* TryTalkToQuestTarget(Player& bot, QuestPlanData const& data, QuestSpawn const& target)
{
    if (bot.GetQuestStatus(data.questId) != QUEST_STATUS_INCOMPLETE)
        return "talk-objective-inactive";
    QuestObjectiveData const* objective = nullptr;
    for (QuestObjectiveData const& candidate : data.objectives)
        if (candidate.kind == QuestObjectiveKind::Talk && candidate.entry == target.entry &&
            bot.GetQuestObjectiveCounter(candidate.id) < candidate.amount)
        {
            objective = &candidate;
            break;
        }
    if (!objective)
        return "talk-objective-inactive";
    if (!bot.IsAlive() || bot.IsInCombat() || bot.GetGroup() || bot.IsMounted() ||
        bot.HasUnitState(UNIT_STATE_ROOT | UNIT_STATE_STUNNED | UNIT_STATE_LOST_CONTROL) ||
        bot.IsNonMeleeSpellCasted(false))
        return "talk-interaction-blocked";
    if (char const* rejection = QuestTalkApproachRejection(bot, target))
        return rejection;
    Creature* npc = FindTalkTarget(bot, target);
    if (!npc)
        return "talk-target-unavailable";
    uint32 const before = bot.GetQuestObjectiveCounter(objective->id);
    bot.TalkedToCreature(npc->GetEntry(), npc->GetGUID());
    return bot.GetQuestObjectiveCounter(objective->id) > before ? "talked" : "talk-no-quest-progress";
}

class QuestExecutor final : public ActivityExecutor
{
public:
    QuestExecutor(PlayerbotAI& ai, QuestPlanData const& data, std::optional<QuestSpawn> const& starter,
        bool observeExplore)
        : _data(data), _scheduledStarter(starter), _observeExplore(observeExplore), _hunt(ai),
          _movement(ai, [this] { return _hunt.Safety().RouteSafe(); }),
          _travel(_movement), _preparation(ai, _hunt.Safety()), _clearance(ai, _hunt) { }
    ActivityType GetType() const override { return ActivityType::Quest; }
    void Start(PlayerbotAI& ai) override
    {
        Player& bot = *ai.GetBot();
        _guid = bot.GetGUID().GetCounter();
        _context = {bot.GetMapId(), bot.GetInstanceId(), bot.GetPhaseMask(),
            bot.GetPositionX(), bot.GetPositionY(), bot.GetPositionZ(), 1.0f};
        _wallStartedAt = _startedAt = _progressAt = getMSTime();
        _result = ActivityResult::Running;
        QuestPlayerSnapshot const player = ReadQuestPlayer(_data, bot);
        _hadQuest = player.progress != QuestProgress::NotTaken;
        _counters = player.counters;
        if (player.progress == QuestProgress::Rewarded)
            Fail("already-rewarded");
        if (_result == ActivityResult::Running)
        {
            if (char const* reason = QuestExecutionRejection(bot, _data, player))
                Fail(reason);
            else if (!_movement.IsValid(_context))
                Fail("invalid-context");
            else if (!ProvisionMissingEquipment(ai, _reason))
                Fail(_reason);
        }
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=start resumed={} result={}",
            _guid, _data.questId, _hadQuest, ToString(_result));
        if (_result == ActivityResult::Running)
            LogEnhancementAbilities(ai); // One diagnostic snapshot, never on the update hot path.
    }
    ActivityResult Update(PlayerbotAI& ai, uint32_t elapsed) override
    {
        Player& bot = *ai.GetBot();
        QuestPlayerSnapshot player;
        if (auto result = PrepareUpdate(ai, bot, player))
            return *result;
        QuestPlan const plan = BuildQuestPlan(_data, player, _data.HasExploreObjective());
        if (char const* reason = UpdatePlanStage(plan))
            return Fail(reason);
        if (_stage == QuestPlanStage::AwaitCompletion)
            return UpdateAwaitCompletion();
        if (_observeExplore && _stage == QuestPlanStage::Explore && plan.objectives.front().candidate &&
            ObserveExploreCrossing(bot, *plan.objectives.front().candidate))
            return ActivityResult::Running;
        bool wasWaitingSafety = false;
        if (auto result = UpdateIdleSystems(bot, elapsed, wasWaitingSafety))
            return *result;
        return UpdateStageTarget(bot, plan, player, elapsed, wasWaitingSafety);
    }
    void Pause(PlayerbotAI&) override
    {
        _clearance.Pause();
        _preparation.Pause();
        if (_travelling)
            _travel.Pause();
    }
    bool Resume(PlayerbotAI& ai) override
    {
        if (_result != ActivityResult::Running || !IsEligibleBot(_guid) || !_movement.IsValid(_context) ||
            QuestExecutionRejection(*ai.GetBot(), _data))
            return false;
        if (_recovering)
        {
            if (IsDeathRecoveryExpired())
                return false;
            QuestPlayerSnapshot const player = ReadQuestPlayer(_data, *ai.GetBot());
            if ((_hadQuest && player.progress == QuestProgress::NotTaken) || player.progress == QuestProgress::Rewarded)
                return false;
            _startedAt += GetMSTimeDiffToNow(_deathAt); // Recovery is not quest work.
            _progressAt = getMSTime(); // Fresh bounded window, not synthetic quest credit.
            _routeProgressAt = getMSTime();
            _recovering = false;
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=resurrected deaths={}",
                _guid, _data.questId, _deaths);
            return true; // Re-read native status/counters and choose a fresh target on Update.
        }
        if (_engaged)
            FinishHuntCombat(*ai.GetBot());
        return !_travelling || _travel.Resume();
    }
    bool SuspendForDeath(PlayerbotAI&) override
    {
        if (_result != ActivityResult::Running)
            return false;
        if (!_recovering)
        {
            _recovering = true;
            _deathAt = getMSTime();
            ++_deaths;
            _preparation.Pause();
            _hunt.Safety().RememberDeath();
            DeferTarget(nullptr); // Death memory owns retry policy.
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=death-wait deaths={}",
                _guid, _data.questId, _deaths);
        }
        return true;
    }
    bool IsDeathRecoveryExpired() const override
    {
        return _recovering && (GetMSTimeDiffToNow(_deathAt) >= 10 * 60 * 1000 ||
            GetMSTimeDiffToNow(_wallStartedAt) >= 45 * 60 * 1000);
    }
    void Interrupt(PlayerbotAI&, InterruptReason reason) override
    {
        Fail(ToString(reason));
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=cancel reason={}",
            _guid, _data.questId, _reason);
    }
    void Finish(PlayerbotAI&, ActivityResult result) override
    {
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=finish result={} rewarded={} reason={} visits={} deaths={}",
            _guid, _data.questId, ToString(result), _rewarded, _reason, _visits, _deaths);
        ClearTarget();
        _preparation.Pause();
    }
    bool ControlsMovement() const override { return (_travelling && _travel.ControlsMovement()) || _preparation.ControlsMovement() || _clearance.ControlsMovement(); }
    bool HoldsNonCombat() const override
    {
        // A pending route may be waiting for an already running native
        // non-combat spline to finish. Do not cancel that spline, but prevent
        // base AI from continuously replacing it before BotLife can acquire
        // the now-idle movement slot.
        return _travelling || _looting || _waitingSafety || _preparation.HoldsNonCombat() || _clearance.HoldsNonCombat();
    }
    char const* FailureReason() const override { return _reason; }

private:
    std::optional<ActivityResult> PrepareUpdate(PlayerbotAI& ai, Player& bot, QuestPlayerSnapshot& player)
    {
        if (_result != ActivityResult::Running)
            return _result;
        if (_recovering)
            return IsDeathRecoveryExpired() ? Fail("death-recovery-timeout") : ActivityResult::Running;
        if (!IsEligibleBot(_guid) || !_movement.IsValid(_context))
            return Fail("invalid-context");
        player = ReadQuestPlayer(_data, bot);
        if (char const* reason = QuestExecutionRejection(bot, _data, player))
            return Fail(reason);
        if (GetMSTimeDiffToNow(_startedAt) >= 30 * 60 * 1000 ||
            GetMSTimeDiffToNow(_wallStartedAt) >= 45 * 60 * 1000)
            return Fail("quest-timeout");
        if (char const* reason = TrackPlayerProgress(player))
            return Fail(reason);
        return std::nullopt;
    }
    std::optional<ActivityResult> UpdateIdleSystems(Player& bot, uint32_t elapsed, bool& wasWaitingSafety)
    {
        if (_clearance.Active())
            return UpdateClearance(elapsed);
        if (_looting)
            return UpdateLoot(bot, elapsed);
        if (!_engaged && !_hunt.IsFighting())
        {
            PreparationResult const preparation = UpdatePreparation(elapsed);
            if (preparation == PreparationResult::Failed)
                return Fail(_preparation.Reason());
            if (preparation == PreparationResult::Waiting)
                return ActivityResult::Running;
        }
        wasWaitingSafety = _waitingSafety;
        if (!_engaged && !_hunt.IsFighting() && GetMSTimeDiffToNow(_routeProgressAt) >= 180000)
            return Fail("quest-route-no-progress");
        if (_safetyCooldown && GetMSTimeDiffToNow(_safetyAt) < _safetyDelay)
            return ActivityResult::Running;
        _safetyCooldown = false;
        _waitingSafety = false;
        if (_detouring)
            return UpdateDetour(elapsed);
        return std::nullopt;
    }
    ActivityResult UpdateStageTarget(Player& bot, QuestPlan const& plan, QuestPlayerSnapshot const& player,
        uint32_t elapsed, bool wasWaitingSafety)
    {
        if (_stage == QuestPlanStage::Hunt)
        {
            if (auto result = UpdateHuntStage(bot, player, wasWaitingSafety))
                return *result;
        }
        else if (_stage == QuestPlanStage::Interact || _stage == QuestPlanStage::Talk)
        {
            QuestObjectiveKind const kind = _stage == QuestPlanStage::Interact ?
                QuestObjectiveKind::GameObject : QuestObjectiveKind::Talk;
            char const* const noCandidate = _stage == QuestPlanStage::Interact ?
                "no-quest-object-candidate" : "no-quest-talk-candidate";
            if (auto result = SelectObjectiveTarget(plan, player, kind, noCandidate))
                return *result;
        }
        else if (_stage == QuestPlanStage::Explore)
        {
            if (auto result = UpdateExploreTarget(bot, plan))
                return *result;
        }
        else if (!_target)
        {
            _target = _stage == QuestPlanStage::Acquire ?
                (_scheduledStarter ? _scheduledStarter : plan.starter) : plan.ender;
        }
        return AdvanceStageTarget(bot, elapsed);
    }
    ActivityResult AdvanceStageTarget(Player& bot, uint32_t elapsed)
    {
        if (!_target)
            return Fail("missing-target");
        if (_stage == QuestPlanStage::TurnIn && !_hunt.IsFighting())
        {
            char const* reason = nullptr;
            if (FindReachableQuestEnder(bot, _data.questId, *_target, reason))
                return FinishTurnIn(bot);
        }
        if (auto result = UpdateRouteSafety())
            return *result;
        if (auto result = TryStageInteraction(bot))
            return *result;
        return UpdateTravel(bot, elapsed);
    }
    char const* TrackPlayerProgress(QuestPlayerSnapshot const& player)
    {
        if (!_routeObserved || (player.x - _routeX) * (player.x - _routeX) +
            (player.y - _routeY) * (player.y - _routeY) + (player.z - _routeZ) * (player.z - _routeZ) >= 9)
        {
            _routeObserved = true;
            _routeX = player.x; _routeY = player.y; _routeZ = player.z;
            _routeProgressAt = getMSTime();
        }
        if (_hadQuest && player.progress == QuestProgress::NotTaken)
            return "quest-removed";
        for (QuestObjectiveData const& objective : _data.objectives)
        {
            auto const current = player.counters.find(objective.id);
            uint32 const value = current == player.counters.end() ? 0 : current->second;
            if (value > _counters[objective.id])
            {
                _progressAt = getMSTime();
                TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=progress objective={} count={} required={}",
                    _guid, _data.questId, objective.id, value, objective.amount);
            }
        }
        _counters = player.counters;
        return nullptr;
    }
    char const* UpdatePlanStage(QuestPlan const& plan)
    {
        if (plan.stage == QuestPlanStage::Rejected)
            return ToString(plan.reason);
        if (plan.stage == QuestPlanStage::Done)
            return "rewarded-externally";
        if (plan.stage != _stage)
        {
            ClearTarget();
            _stage = plan.stage;
            _detourAttempts = 0;
            _detourWaits = 0;
            _noSafeSince = 0;
            _routeProgressAt = getMSTime();
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=stage stage={}",
                _guid, _data.questId, ToString(_stage));
        }
        return nullptr;
    }
    ActivityResult UpdateAwaitCompletion()
    {
        if (GetMSTimeDiffToNow(_progressAt) >= 180000)
            return Fail("native-completion-timeout");
        return ActivityResult::Running;
    }
    ActivityResult UpdateClearance(uint32_t elapsed)
    {
        ClearanceResult const result = _clearance.Update(elapsed);
        if (result == ClearanceResult::Failed)
            DeferTarget();
        if (result != ClearanceResult::Running)
            _preparation.RequireRecovery();
        return ActivityResult::Running;
    }
    PreparationResult UpdatePreparation(uint32_t elapsed)
    {
        if (_preparation.NeedsService())
        {
            _travel.Cancel();
            _travelling = false;
            _detouring = false;
        }
        PreparationResult const preparation = _preparation.Update(elapsed);
        if (preparation == PreparationResult::Waiting)
        {
            _startedAt += elapsed;
            _progressAt += elapsed;
            _routeProgressAt = getMSTime();
        }
        return preparation;
    }
    ActivityResult UpdateDetour(uint32_t elapsed)
    {
        _hunt.Safety().SetTarget(0);
        if (!_hunt.Safety().CanApproach(_detourPoint) ||
            (_travel.ControlsMovement() && !_hunt.Safety().RouteSafe()))
        {
            DeferTarget();
            return ActivityResult::Running;
        }
        TravelStatus const detour = _travel.Update(elapsed);
        if (detour == TravelStatus::Arrived)
        {
            _travel.Cancel();
            _detouring = _travelling = false;
            _detourAttempts = 0;
            _detourWaits = 0;
            TC_LOG_INFO("playerbots.botlife", "BotLife detour guid={} event=waypoint-reached", _guid);
            return ActivityResult::Running;
        }
        if (detour == TravelStatus::Failed || detour == TravelStatus::Cancelled)
            DeferTarget();
        return ActivityResult::Running;
    }
    std::optional<ActivityResult> UpdateHuntStage(Player& bot, QuestPlayerSnapshot const& player, bool wasWaitingSafety)
    {
        if (_engaged)
        {
            UpdateEngagedHunt(bot);
            return ActivityResult::Running;
        }
        if (_hunt.IsFighting())
            return ActivityResult::Running;
        if (bot.IsMounted())
        {
            ClearTarget();
            return ActivityResult::Running;
        }
        if (!_target)
        {
            if (auto result = SelectHuntTarget(player, wasWaitingSafety))
                return *result;
        }
        if (TryEngageHuntTarget())
            return ActivityResult::Running;
        return std::nullopt;
    }
    void UpdateEngagedHunt(Player& bot)
    {
        if (GetMSTimeDiffToNow(_engagedAt) >= 30000 && _hunt.CancelUnstartedAttack(*_target))
            RetireTarget();
        else if (!_hunt.IsAlive(*_target))
            FinishHuntCombat(bot);
        else if (GetMSTimeDiffToNow(_engagedAt) >= 30000 && !_hunt.IsFighting())
            RetireTarget();
    }
    std::optional<ActivityResult> SelectHuntTarget(QuestPlayerSnapshot const& player, bool wasWaitingSafety)
    {
        if (_visits >= 128)
            return Fail("target-limit");
        auto const excluded = ExcludedSpawns();
        std::optional<QuestSpawn> obstructed;
        uint32 blocker = 0;
        _target = _hunt.Choose(_data, player, excluded, &obstructed, &blocker);
        if (!_target && obstructed)
        {
            _target = obstructed;
            if (TryDetour() || TryClearRoute(blocker))
                return ActivityResult::Running;
            _target.reset();
        }
        if (_target)
        {
            _noSafeSince = 0;
            return std::nullopt;
        }
        if (!_noSafeSince)
            _noSafeSince = getMSTime();
        if (GetMSTimeDiffToNow(_noSafeSince) >= 60000)
            return Fail("no-safe-quest-target");
        if (!wasWaitingSafety)
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=wait reason=no-safe-quest-target",
                _guid, _data.questId);
        WaitForSafety();
        return ActivityResult::Running;
    }
    bool TryEngageHuntTarget()
    {
        if (!_hunt.CanEngage(*_target))
            return false;
        _travel.Cancel();
        _travelling = false;
        if (_hunt.Engage(*_target, false, _data.HasLootObjective() ? &_engagedGuid : nullptr))
        {
            CountVisit();
            _engaged = true;
            _engagedAt = getMSTime();
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=engage spawn={} entry={}",
                _guid, _data.questId, _target->guid, _target->entry);
        }
        else
            RetireTarget();
        return true;
    }
    std::optional<ActivityResult> SelectObjectiveTarget(QuestPlan const& plan, QuestPlayerSnapshot const& player,
        QuestObjectiveKind kind, char const* noCandidateReason)
    {
        if (!_target)
        {
            if (_visits >= 128)
                return Fail("target-limit");
            auto const excluded = ExcludedSpawns();
            _target = NearestObjectiveCandidate(_data, plan, player, kind, excluded);
        }
        if (!_target)
        {
            if (_deferred.empty())
                return Fail(noCandidateReason);
            WaitForSafety();
            return ActivityResult::Running;
        }
        return std::nullopt;
    }
    std::optional<ActivityResult> UpdateExploreTarget(Player& bot, QuestPlan const& plan)
    {
        if (_exploreArrived)
            return GetMSTimeDiffToNow(*_exploreArrived) < 5000 ? ActivityResult::Running : Fail("explore-entry-not-credited");
        auto const& area = *plan.objectives.front().candidate;
        auto const* trigger = sAreaTriggerStore.LookupEntry(area.entry);
        if (!trigger)
            return Fail("missing-explore-area");
        bool const inside = bot.IsInAreaTrigger(trigger);
        if (_leavingExplore && !inside)
        {
            ClearTarget();
            _leavingExplore = false;
        }
        if (!_target)
        {
            _leavingExplore = inside;
            _target = inside ? plan.ender : plan.objectives.front().candidate;
        }
        return std::nullopt;
    }
    std::optional<ActivityResult> UpdateRouteSafety()
    {
        _hunt.Safety().SetTarget(_stage == QuestPlanStage::Hunt ? _target->guid : 0);
        if (_hunt.Safety().CanApproach(RouteTarget()) &&
            (!_travel.ControlsMovement() || _hunt.Safety().RouteSafe()))
            return std::nullopt;
        if (std::strcmp(_hunt.Safety().Reason(), "hostile-on-route") == 0)
        {
            uint32 const blocker = _hunt.Safety().Blocker();
            if (TryDetour() || TryClearRoute(blocker))
                return ActivityResult::Running;
        }
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=unsafe-route spawn={}",
            _guid, _data.questId, _target->guid);
        if (HasAlternativeSpawns())
            DeferTarget();
        else
        {
            ClearTarget();
            WaitForSafety();
        }
        return ActivityResult::Running;
    }
    std::optional<ActivityResult> TryStageInteraction(Player& bot)
    {
        char const* rejection = nullptr;
        if (_stage == QuestPlanStage::Interact && TryInteractWithTarget(bot, rejection))
            return ActivityResult::Running;
        if (_stage == QuestPlanStage::Talk && TryTalkWithTarget(bot, rejection))
            return ActivityResult::Running;
        return std::nullopt;
    }
    ActivityResult UpdateTravel(Player& bot, uint32_t elapsed)
    {
        if (!_travelling)
        {
            TravelTarget target = _context;
            target.x = _target->x; target.y = _target->y; target.z = _target->z;
            StartTravel(target);
            _travelling = true;
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=travel stage={} spawn={} entry={}",
                _guid, _data.questId, ToString(_stage), _target->guid, _target->entry);
        }
        TravelStatus const travel = _travel.Update(elapsed);
        if (_stage == QuestPlanStage::Hunt && _travel.ControlsMovement())
            CountVisit();
        if (travel == TravelStatus::Failed || travel == TravelStatus::Cancelled)
            return HandleTravelFailure();
        if (travel == TravelStatus::Arrived)
            return HandleTravelArrival(bot);
        return _result;
    }
    ActivityResult HandleTravelFailure()
    {
        if (_travel.GetFailure() == TravelFailure::UnsafeRoute &&
            std::strcmp(_hunt.Safety().Reason(), "hostile-on-route") == 0)
        {
            uint32 const blocker = _hunt.Safety().Blocker();
            if (TryDetour() || TryClearRoute(blocker))
                return ActivityResult::Running;
        }
        if (_travel.GetFailure() == TravelFailure::UnsafeRoute)
        {
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=skip spawn={} reason={}",
                _guid, _data.questId, _target->guid, ToString(_travel.GetFailure()));
            if (HasAlternativeSpawns())
                DeferTarget();
            else
            {
                ClearTarget();
                WaitForSafety();
            }
            return ActivityResult::Running;
        }
        if (!HasAlternativeSpawns() || _travel.GetFailure() == TravelFailure::MovementLost ||
            _travel.GetFailure() == TravelFailure::InvalidTarget || _travel.GetFailure() == TravelFailure::RecoveryExhausted)
            return Fail(ToString(_travel.GetFailure()));
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=skip spawn={} reason={}",
            _guid, _data.questId, _target->guid, ToString(_travel.GetFailure()));
        RetireTarget();
        return _result;
    }
    ActivityResult HandleTravelArrival(Player& bot)
    {
        _travel.Cancel();
        _travelling = false;
        if (_stage == QuestPlanStage::Hunt)
        {
            CountVisit();
            RetireTarget();
        }
        else if (_stage == QuestPlanStage::Interact)
        {
            char const* rejection = nullptr;
            if (TryInteractWithTarget(bot, rejection))
                return ActivityResult::Running;
            CountVisit();
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=object spawn={} reason={}",
                _guid, _data.questId, _target->guid, rejection);
            RetireTarget();
        }
        else if (_stage == QuestPlanStage::Talk)
        {
            char const* rejection = nullptr;
            if (TryTalkWithTarget(bot, rejection))
                return ActivityResult::Running;
            CountVisit();
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=talk spawn={} reason={}",
                _guid, _data.questId, _target->guid, rejection);
            RetireTarget();
        }
        else if (_stage == QuestPlanStage::Explore)
        {
            if (_leavingExplore)
                return Fail("no-exit-on-explore-route");
            _exploreArrived = getMSTime();
        }
        else if (_stage == QuestPlanStage::Acquire)
        {
            if (!TryAcceptQuest(bot, _data, *_target, _reason))
                return Fail(_reason);
            _hadQuest = true;
            _progressAt = getMSTime();
            ClearTarget();
        }
        else
            return FinishTurnIn(bot);
        return _result;
    }
    bool TryInteractWithTarget(Player& bot, char const*& rejection)
    {
        GameObject* object = FindQuestObject(bot, *_target);
        rejection = QuestObjectApproachRejection(bot, object);
        if (rejection)
            return false;
        _travel.Cancel();
        _travelling = false;
        CountVisit();
        QuestObjectUseResult const use = TryUseQuestObject(bot, *object, _data);
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=object spawn={} reason={}",
            _guid, _data.questId, _target->guid, use.reason);
        if (use.retryable)
            DeferTarget(use.reason);
        else
            RetireTarget();
        return true;
    }
    bool TryTalkWithTarget(Player& bot, char const*& rejection)
    {
        rejection = QuestTalkApproachRejection(bot, *_target);
        if (rejection)
            return false;
        _travel.Cancel();
        _travelling = false;
        CountVisit();
        char const* const reason = TryTalkToQuestTarget(bot, _data, *_target);
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=talk spawn={} reason={}",
            _guid, _data.questId, _target->guid, reason);
        if (std::strcmp(reason, "talked") == 0)
            RetireTarget();
        else
            DeferTarget(reason);
        return true;
    }

    bool ObserveExploreCrossing(Player& bot, QuestSpawn const& area)
    {
        auto const* trigger = sAreaTriggerStore.LookupEntry(area.entry);
        if (!trigger)
            return false;
        if (!bot.IsInAreaTrigger(trigger))
        {
            _exploreOutsideSpline.reset();
            if (!bot.movespline->Finalized())
                _exploreOutsideSpline = bot.movespline->GetId();
            return false;
        }
        bool const crossed = _exploreOutsideSpline && *_exploreOutsideSpline == bot.movespline->GetId();
        _exploreOutsideSpline.reset();
        if (!crossed)
            return false;
        auto const* quests = sObjectMgr->GetQuestsForAreaTrigger(area.entry);
        if (!quests || !quests->count(_data.questId))
            return false;
        ProcessPlayerAreaTrigger(&bot, area.entry, true);
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=area-entry trigger={} spline={}",
            _guid, _data.questId, area.entry, bot.movespline->GetId());
        return true;
    }

    void StartTravel(TravelTarget const& target)
    {
        // Quest legs can span several hundred yards at low level; keep the
        // per-leg timeout below the overall QuestRun work cap while not
        // killing a healthy long TurnIn/Explore leg at the 120 s default.
        TravelLimits limits;
        limits.timeoutMs = 300000;
        _travel.Start(target, limits);
    }

    ActivityResult FinishTurnIn(Player& bot)
    {
        _travel.Cancel();
        if (!TryTurnInQuest(bot, _data, *_target, _reason))
            return Fail(_reason);
        _rewarded = true;
        _result = ActivityResult::Completed;
        ClearTarget();
        return _result;
    }

    bool HasAlternativeSpawns() const
    {
        return _stage == QuestPlanStage::Hunt || _stage == QuestPlanStage::Interact ||
            _stage == QuestPlanStage::Talk;
    }

    std::unordered_set<uint32_t> ExcludedSpawns()
    {
        // Recheck a patrol veto after a cooldown, preserving permanent visits and budgets.
        auto excluded = _visited;
        for (auto it = _deferred.begin(); it != _deferred.end();)
            if (GetMSTimeDiffToNow(it->second) >= 45000)
                it = _deferred.erase(it);
            else
            {
                excluded.insert(it->first);
                ++it;
            }
        return excluded;
    }

    QuestSpawn RouteTarget() const
    {
        QuestSpawn destination = *_target;
        // The safety layer resolves creature entries. A gameobject is a fixed destination.
        if (_stage == QuestPlanStage::Interact || (_stage == QuestPlanStage::Explore && !_leavingExplore) ||
            (_stage == QuestPlanStage::TurnIn && destination.isGameObject))
            destination.entry = 0;
        return destination;
    }

    void FinishHuntCombat(Player& bot)
    {
        if (_data.HasLootObjective() && FindQuestCorpse(bot, _engagedGuid, *_target))
        {
            _engaged = false;
            _looting = true;
            _lootStartedAt = getMSTime();
            return;
        }
        RetireTarget();
    }

    ActivityResult UpdateLoot(Player& bot, uint32_t elapsed)
    {
        Creature* corpse = FindQuestCorpse(bot, _engagedGuid, *_target);
        if (!corpse)
            return FinishLoot("loot-corpse-unavailable");
        if (GetMSTimeDiffToNow(_lootStartedAt) >= 20000)
            return FinishLoot("loot-timeout");
        if (_hunt.IsFighting())
            return ActivityResult::Running;
        if (corpse->GetLootRecipient() != &bot)
            return FinishLoot("loot-not-owned");

        QuestSpawn destination = *_target;
        destination.x = corpse->GetPositionX();
        destination.y = corpse->GetPositionY();
        destination.z = corpse->GetPositionZ();
        _hunt.Safety().SetTarget(0);
        if (!_hunt.Safety().CanApproach(destination) || (_travel.ControlsMovement() && !_hunt.Safety().RouteSafe()))
            return FinishLoot("loot-unsafe-route");
        if (bot.IsWithinDistInMap(corpse, INTERACTION_DISTANCE) && bot.IsWithinLOSInMap(corpse))
        {
            _travel.Cancel();
            return FinishLoot(TryLootQuestItem(bot, *corpse, _data));
        }
        if (!_travelling)
        {
            TravelTarget point = _context;
            point.x = destination.x;
            point.y = destination.y;
            point.z = destination.z;
            StartTravel(point);
            _travelling = true;
        }
        TravelStatus const travel = _travel.Update(elapsed);
        if (travel == TravelStatus::Failed || travel == TravelStatus::Cancelled || travel == TravelStatus::Arrived)
            return FinishLoot("loot-out-of-range");
        return ActivityResult::Running;
    }

    ActivityResult FinishLoot(char const* reason)
    {
        TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=loot spawn={} reason={}",
            _guid, _data.questId, _target->guid, reason);
        if (std::strcmp(reason, "loot-storage-refused") == 0)
            return Fail(reason);
        RetireTarget();
        return ActivityResult::Running;
    }

    void CountVisit()
    {
        if (!_visitCounted)
        {
            _visitCounted = true;
            if (_target && _countedVisits.insert(_target->guid).second)
                ++_visits; // One visit per spawn even after a temporary route retry.
        }
    }
    void WaitForSafety()
    {
        _waitingSafety = _safetyCooldown = true;
        _safetyAt = getMSTime();
        _safetyDelay = 5000;
        // Wake when the nearest deferred spawn becomes eligible, not one
        // full polling interval later. uint32 subtraction remains wrap-safe.
        for (auto const& entry : _deferred)
        {
            uint32 const age = GetMSTimeDiffToNow(entry.second);
            if (age < 45000)
                _safetyDelay = std::min(_safetyDelay, 45000u - age);
        }
    }
    bool TryClearRoute(uint32 blocker)
    {
        if (_clearance.Attempted(blocker) && !_clearance.Cleared(blocker))
        {
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=retire spawn={} reason=blocker-already-attempted blocker={}",
                _guid, _data.questId, _target ? _target->guid : 0, blocker);
            if (HasAlternativeSpawns())
                RetireTarget();
            else
            {
                ClearTarget();
                WaitForSafety();
            }
            return true;
        }
        if (!_clearance.Start(blocker))
            return false;
        _preparation.RequireRecovery();
        _travel.Cancel();
        _travelling = false;
        _waitingSafety = false;
        return true;
    }
    bool TryDetour()
    {
        if (!_target || _detourAttempts >= 8 || _hunt.IsFighting())
            return false;
        _hunt.Safety().SetTarget(_stage == QuestPlanStage::Hunt ? _target->guid : 0);
        auto point = _hunt.Safety().FindDetour(RouteTarget());
        if (!point)
        {
            if (_hunt.Safety().DetourPending() && _detourWaits < 2)
            {
                ++_detourWaits;
                _travel.Cancel();
                _travelling = false;
                WaitForSafety(); // Preserve this target for one more search tick, then defer/clear.
                return true;
            }
            return false;
        }
        _detourWaits = 0;
        _travel.Cancel();
        _detourPoint = *point;
        TravelTarget waypoint = _context;
        waypoint.x = point->x; waypoint.y = point->y; waypoint.z = point->z;
        _hunt.Safety().SetTarget(0);
        StartTravel(waypoint);
        ++_detourAttempts;
        _detouring = _travelling = true;
        _waitingSafety = false;
        return true;
    }
    void ClearTarget()
    {
        _clearance.Cancel();
        _travel.Cancel();
        _travelling = _engaged = _looting = _visitCounted = _detouring = false;
        _engagedGuid = {};
        _target.reset();
        _exploreOutsideSpline.reset();
        _detourWaits = 0;
        _noSafeSince = 0;
        _hunt.Safety().SetTarget(0);
    }
    void RetireTarget()
    {
        if (_target)
        {
            _visited.insert(_target->guid);
            _deferred.erase(_target->guid);
            _spawnFailures.erase(_target->guid);
        }
        ClearTarget();
    }
    void DeferTarget(char const* failure = "repeated-unsafe-route")
    {
        if (_target)
        {
            uint32 const spawn = _target->guid;
            if (failure && ++_spawnFailures[spawn] >= 2)
            {
                TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=retire spawn={} reason={} failures={}",
                    _guid, _data.questId, spawn, failure, _spawnFailures[spawn]);
                RetireTarget();
                return;
            }
            _deferred[spawn] = getMSTime();
        }
        ClearTarget();
        WaitForSafety();
    }
    ActivityResult Fail(char const* reason)
    {
        _reason = reason;
        ClearTarget();
        _preparation.Pause();
        return _result = ActivityResult::Failed;
    }
    QuestPlanData const& _data;
    std::optional<QuestSpawn> _scheduledStarter;
    bool _observeExplore = false;
    QuestHunt _hunt;
    NativeTravelMovement _movement;
    TravelExecutor _travel;
    QuestPreparation _preparation;
    RouteClearance _clearance;
    TravelTarget _context;
    std::optional<QuestSpawn> _target;
    ObjectGuid _engagedGuid;
    uint32 _lootStartedAt = 0;
    bool _looting = false;
    QuestSpawn _detourPoint{};
    uint32 _detourAttempts = 0;
    uint32 _detourWaits = 0;
    uint32 _noSafeSince = 0;
    bool _detouring = false;
    std::unordered_set<uint32_t> _visited;
    std::unordered_set<uint32_t> _countedVisits;
    std::unordered_map<uint32_t, uint32_t> _deferred;
    std::unordered_map<uint32_t, uint32_t> _spawnFailures;
    std::unordered_map<uint32_t, uint32_t> _counters;
    QuestPlanStage _stage = QuestPlanStage::Rejected;
    ActivityResult _result = ActivityResult::Failed;
    uint32 _guid = 0, _startedAt = 0, _progressAt = 0, _engagedAt = 0, _visits = 0;
    uint32 _wallStartedAt = 0, _deathAt = 0, _deaths = 0;
    uint32 _routeProgressAt = 0;
    float _routeX = 0, _routeY = 0, _routeZ = 0;
    std::optional<uint32> _exploreArrived;
    std::optional<uint32> _exploreOutsideSpline;
    bool _leavingExplore = false;
    bool _routeObserved = false;
    uint32 _safetyAt = 0, _safetyDelay = 5000;
    bool _recovering = false;
    bool _visitCounted = false, _safetyCooldown = false;
    bool _waitingSafety = false;
    bool _travelling = false, _engaged = false, _hadQuest = false, _rewarded = false;
    char const* _reason = "running";
};
}

std::unique_ptr<ActivityExecutor> MakeQuestExecutor(PlayerbotAI& ai, QuestPlanData const& data,
    std::optional<QuestSpawn> const& starter, bool observeExplore)
{
    return std::make_unique<QuestExecutor>(ai, data, starter, observeExplore);
}

std::unique_ptr<ActivityExecutor> MakeQuestExecutor(PlayerbotAI& ai, QuestPlanData const& data,
    std::optional<QuestSpawn> const& starter)
{
    return MakeQuestExecutor(ai, data, starter, false);
}

std::unique_ptr<ActivityExecutor> MakeQuestExecutor(PlayerbotAI& ai, QuestPlanData const& data)
{
    return MakeQuestExecutor(ai, data, std::nullopt, false);
}
}
