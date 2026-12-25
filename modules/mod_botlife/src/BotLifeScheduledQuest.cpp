#include "BotLifeScheduledQuest.h"

#include "BotLifeConfig.h"
#include "BotLifeQuestData.h"
#include "BotLifeQuestExecutor.h"
#include "BotLifeQuestSelection.h"
#include "BotLifeServices.h"
#include "BotLifeWalk.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <map>
#include <set>
#include <string>
#include <string_view>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "Config.h"
#include "Log.h"
#include "Player.h"
#include "PlayerbotAI.h"
#include "Timer.h"
#include "Util.h"

namespace BotLife
{
namespace
{
constexpr size_t MaxScheduledQuestIds = 4096;
std::vector<uint32_t> configuredQuests;
std::map<uint32_t, QuestPlanData> catalogs;
std::unordered_map<uint32_t, std::vector<uint32_t>> catalogsByMap;
bool enabled = false;

double DistanceSquared(QuestSpawn const& target, QuestPlayerSnapshot const& player)
{
    double const dx = double(target.x) - player.x;
    double const dy = double(target.y) - player.y;
    double const dz = double(target.z) - player.z;
    return dx * dx + dy * dy + dz * dz;
}

double PlanDistanceSquared(QuestPlan const& plan, QuestPlayerSnapshot const& player)
{
    if (plan.stage == QuestPlanStage::Acquire && plan.starter)
        return DistanceSquared(*plan.starter, player);
    if (plan.stage == QuestPlanStage::TurnIn && plan.ender)
        return DistanceSquared(*plan.ender, player);
    if (plan.stage == QuestPlanStage::Hunt)
    {
        double best = std::numeric_limits<double>::infinity();
        for (QuestObjectivePlan const& objective : plan.objectives)
            if (objective.remaining && objective.candidate)
                best = std::min(best, DistanceSquared(*objective.candidate, player));
        return best;
    }
    return plan.stage == QuestPlanStage::AwaitCompletion ? 0.0 :
        std::numeric_limits<double>::infinity();
}

QuestStarterRoute StarterRoute(Player const& bot, uint32_t quest, QuestSpawn const& starter)
{
    return {quest, starter.guid, starter.mapId, bot.GetInstanceId(), bot.GetPhaseMask()};
}

QuestPlanData const* SelectCatalog(Player& bot, QuestAcquireHistory const& history,
    std::optional<QuestSpawn>& selectedStarter, char const*& reason)
{
    auto const mapQuests = catalogsByMap.find(bot.GetMapId());
    if (mapQuests == catalogsByMap.end())
    {
        reason = "no-eligible-candidate";
        return nullptr;
    }
    std::vector<ScheduledQuestCandidate> candidates;
    candidates.reserve(mapQuests->second.size());
    std::map<uint32_t, QuestSpawn> starters;
    uint32_t const now = getMSTime();
    bool activeQuest = false;
    bool deferred = false;
    for (uint32_t questId : mapQuests->second)
    {
        auto const catalog = catalogs.find(questId);
        if (catalog == catalogs.end())
            continue;
        QuestPlanData const& data = catalog->second;
        QuestPlayerSnapshot const player = ReadQuestPlayer(data, bot);
        activeQuest |= player.progress == QuestProgress::Active || player.progress == QuestProgress::Complete;
        QuestPlan plan = BuildQuestPlan(data, player);
        if (plan.stage == QuestPlanStage::Acquire)
        {
            std::unordered_set<uint32_t> excluded;
            while (plan.starter && history.Remaining(StarterRoute(bot, questId, *plan.starter),
                std::sqrt(DistanceSquared(*plan.starter, player)), now))
            {
                excluded.insert(plan.starter->guid);
                plan.starter = FindNearestQuestSpawn(data.starters, player, &excluded);
                deferred = true;
            }
            if (!plan.starter)
                continue;
            starters.emplace(questId, *plan.starter);
        }
        candidates.push_back({questId, plan.stage, PlanDistanceSquared(plan, player)});
    }
    std::optional<uint32_t> const selected = SelectScheduledQuest(candidates, !activeQuest);
    if (!selected)
    {
        reason = activeQuest ? "active-unplannable" : deferred ? "acquire-route-backoff" : "no-eligible-candidate";
        return nullptr;
    }
    if (auto starter = starters.find(*selected); starter != starters.end())
        selectedStarter = starter->second;
    auto const it = catalogs.find(*selected);
    reason = it == catalogs.end() ? "catalog-missing" : "selected";
    return it == catalogs.end() ? nullptr : &it->second;
}

class ScheduledQuestExecutor final : public ActivityExecutor
{
public:
    ScheduledQuestExecutor(uint32_t duration, QuestAcquireHistory& history) : _history(history), _duration(duration) { }

    ActivityType GetType() const override { return ActivityType::Quest; }

    void Start(PlayerbotAI& ai) override
    {
        _elapsed = 0;
        _result = ActivityResult::Failed;
        Player* bot = ai.GetBot();
        char const* selection = bot ? "no-eligible-candidate" : "missing-bot";
        _starter.reset();
        QuestPlanData const* data = bot ? SelectCatalog(*bot, _history, _starter, selection) : nullptr;
        if (!data)
        {
            TC_LOG_INFO("playerbots.botlife", "BotLife scheduled-quest guid={} event=select result=none reason={}",
                bot ? bot->GetGUID().GetCounter() : 0, selection);
            return;
        }
        _questId = data->questId;
        if (_starter)
            _startDistance = bot->GetExactDist(_starter->x, _starter->y, _starter->z);
        else
            _history.Accepted(_questId);
        _inner = MakeQuestExecutor(ai, *data, _starter);
        if (!_inner)
            return;
        _inner->Start(ai);
        _result = ActivityResult::Running;
        TC_LOG_INFO("playerbots.botlife", "BotLife scheduled-quest guid={} event=select quest={} budget_ms={}",
            bot->GetGUID().GetCounter(), _questId, _duration);
    }

    ActivityResult Update(PlayerbotAI& ai, uint32_t elapsed) override
    {
        if (_result != ActivityResult::Running || !_inner)
            return _result;
        uint32_t const available = std::numeric_limits<uint32_t>::max() - _elapsed;
        _elapsed += std::min(elapsed, available);
        if (_elapsed >= _duration)
        {
            if (Player* bot = ai.GetBot(); bot && _starter)
            {
                if (bot->GetQuestStatus(_questId) == QUEST_STATUS_NONE)
                {
                    double const distance = bot->GetExactDist(_starter->x, _starter->y, _starter->z);
                    uint32_t const delay = _history.BudgetExpired(StarterRoute(*bot, _questId, *_starter),
                        _startDistance, distance, getMSTime(), GetScheduleSettings().outingCooldownMs);
                    TC_LOG_INFO("playerbots.botlife", "BotLife scheduled-quest guid={} quest={} event=acquire-budget spawn={} start_distance={} end_distance={} retry_ms={}",
                        bot->GetGUID().GetCounter(), _questId, _starter->guid, _startDistance, distance, delay);
                }
                else
                    _history.Accepted(_questId);
            }
            _inner->Interrupt(ai, InterruptReason::BudgetExpired);
            TC_LOG_INFO("playerbots.botlife", "BotLife scheduled-quest guid={} quest={} event=budget-expired elapsed_ms={}",
                ai.GetBot() ? ai.GetBot()->GetGUID().GetCounter() : 0, _questId, _elapsed);
            return _result = ActivityResult::Failed;
        }
        ActivityResult const result = _inner->Update(ai, elapsed);
        if (result == ActivityResult::Completed)
            _history.Accepted(_questId);
        if (result == ActivityResult::Completed || result == ActivityResult::Failed)
            _result = result;
        return result;
    }

    void Pause(PlayerbotAI& ai) override { if (_inner) _inner->Pause(ai); }
    bool Resume(PlayerbotAI& ai) override { return _inner && _result == ActivityResult::Running && _inner->Resume(ai); }
    bool SuspendForDeath(PlayerbotAI& ai) override { return _inner && _inner->SuspendForDeath(ai); }
    bool IsDeathRecoveryExpired() const override { return _inner && _inner->IsDeathRecoveryExpired(); }

    void Interrupt(PlayerbotAI& ai, InterruptReason reason) override
    {
        if (_inner && _result == ActivityResult::Running)
            _inner->Interrupt(ai, reason);
        _result = ActivityResult::Failed;
    }

    void Finish(PlayerbotAI& ai, ActivityResult result) override
    {
        if (_inner)
            _inner->Finish(ai, result);
        _inner.reset();
    }

    bool ControlsMovement() const override { return _inner && _inner->ControlsMovement(); }
    bool HoldsNonCombat() const override { return _inner && _inner->HoldsNonCombat(); }

private:
    QuestAcquireHistory& _history;
    std::unique_ptr<ActivityExecutor> _inner;
    std::optional<QuestSpawn> _starter;
    double _startDistance = 0;
    uint32_t _duration = 0;
    uint32_t _elapsed = 0;
    uint32_t _questId = 0;
    ActivityResult _result = ActivityResult::Failed;
};
}

void LoadScheduledQuestConfig()
{
    configuredQuests.clear();
    catalogs.clear();
    enabled = false;
    if (!IsSchedulerEnabled())
        return;

    std::set<uint32_t> unique;
    std::string const list = sConfigMgr->GetStringDefault("AiPlayerbot.BotLife.Scheduler.QuestIds", "");
    for (std::string_view token : Trinity::Tokenize(list, ',', false))
    {
        uint32_t questId = 0;
        auto const parsed = std::from_chars(token.data(), token.data() + token.size(), questId);
        if (parsed.ec != std::errc() || parsed.ptr != token.data() + token.size() || !questId)
        {
            TC_LOG_ERROR("server.loading", "BotLife scheduled quest catalog rejected: invalid QuestIds token '{}'", token);
            configuredQuests.clear();
            return;
        }
        unique.insert(questId);
    }
    if (unique.size() > MaxScheduledQuestIds)
    {
        TC_LOG_ERROR("server.loading", "BotLife scheduled quest catalog rejected: {} ids exceeds limit {}",
            unique.size(), MaxScheduledQuestIds);
        return;
    }
    configuredQuests.assign(unique.begin(), unique.end());
    enabled = !configuredQuests.empty();
    if (IsSchedulerEnabled() && !enabled)
        TC_LOG_WARN("server.loading", "BotLife scheduler has no QuestIds; QUEST remains a non-invasive timed window");
}

void InitializeScheduledQuestData()
{
    if (!enabled)
        return;
    catalogs.clear();
    catalogsByMap.clear();
    uint32_t loaded = 0, rejected = 0;
    for (uint32_t questId : configuredQuests)
    {
        QuestPlanData data = LoadQuestPlanData(questId, true);
        if (data.error != QuestPlanReason::None)
        {
            ++rejected;
            TC_LOG_WARN("server.loading", "BotLife scheduled quest catalog quest={} rejected reason={}",
                questId, ToString(data.error));
            continue;
        }
        if (data.HasObjectObjective() || data.HasExploreObjective())
        {
            ++rejected;
            continue;
        }
        std::unordered_set<uint32_t> maps;
        for (QuestSpawn const& spawn : data.starters)
            maps.insert(spawn.mapId);
        for (QuestSpawn const& spawn : data.enders)
            maps.insert(spawn.mapId);
        for (QuestObjectiveData const& objective : data.objectives)
            for (QuestSpawn const& spawn : objective.candidates)
                maps.insert(spawn.mapId);
        if (maps.empty())
        {
            ++rejected;
            continue;
        }
        catalogs.emplace(questId, std::move(data));
        for (uint32_t mapId : maps)
            catalogsByMap[mapId].push_back(questId);
        ++loaded;
    }
    TC_LOG_INFO("server.loading", "BotLife scheduled quest catalog loaded={} rejected={} configured={} maps={}",
        loaded, rejected, configuredQuests.size(), catalogsByMap.size());
}

bool IsScheduledQuestEnabled() { return enabled && !catalogs.empty() && IsSchedulerEnabled(); }

ActivityContext::ExecutorFactory CreateScheduledExecutorFactory()
{
    // Each activity context owns its factory for the lifetime of one bot.
    return [history = QuestAcquireHistory{}](ActivityType activity, uint32_t duration) mutable -> std::unique_ptr<ActivityExecutor>
    {
        if (activity == ActivityType::Quest && IsScheduledQuestEnabled())
            return std::make_unique<ScheduledQuestExecutor>(duration, history);
        if (IsSchedulerEnabled() && (activity == ActivityType::Town || activity == ActivityType::Leisure))
            return CreateServiceExecutor(activity, duration);
        if (IsSchedulerEnabled() && activity == ActivityType::Walk)
            return CreateWalkExecutor(duration);
        return CreateExecutor(activity, duration);
    };
}
}
