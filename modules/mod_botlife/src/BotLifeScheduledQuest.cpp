#include "BotLifeScheduledQuest.h"

#include "BotLifeConfig.h"
#include "BotLifeQuestData.h"
#include "BotLifeQuestExecutor.h"
#include "BotLifeQuestSelection.h"
#include "BotLifeQueue.h"
#include "BotLifeServices.h"
#include "BotLifeWalk.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <string_view>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "Config.h"
#include "Creature.h"
#include "Log.h"
#include "Map.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "PlayerbotAI.h"
#include "QuestDef.h"
#include "Timer.h"
#include "Util.h"
#include "World.h"

namespace BotLife
{
namespace
{
constexpr size_t MaxScheduledQuestIds = 4096;
constexpr size_t MaxPlanCacheEntries = 128;
constexpr size_t MaxMapIndexes = 8;
constexpr size_t MaxMapIndexEntries = 512;
constexpr size_t MaxDiscoveredGiverEntries = 32;
constexpr size_t MaxDiscoveredQuests = 32;
constexpr int32_t MaxQuestLevelsAboveBot = 3;

std::vector<uint32_t> configuredQuests;
std::map<uint32_t, QuestPlanData> catalogs;
std::unordered_map<uint32_t, std::vector<uint32_t>> catalogsByMap;
bool enabled = false;
bool autoDiscover = false;

// Shared world data is immutable after initialization; auto discovery fills
// these bounded caches lazily from map/AI threads.
std::mutex lazyCacheMutex;
std::unordered_map<uint32_t, std::shared_ptr<QuestPlanData const>> planCache;
std::list<uint32_t> planCacheOrder;
std::unordered_map<uint32_t, std::unordered_map<uint32_t, std::vector<uint32_t>>> mapQuestIndexes;

std::string_view Trim(std::string_view value)
{
    while (!value.empty() && (value.front() == ' ' || value.front() == '\t' || value.front() == '\r' || value.front() == '\n'))
        value.remove_prefix(1);
    while (!value.empty() && (value.back() == ' ' || value.back() == '\t' || value.back() == '\r' || value.back() == '\n'))
        value.remove_suffix(1);
    return value;
}

void ClearLazyCaches()
{
    std::lock_guard<std::mutex> lock(lazyCacheMutex);
    planCache.clear();
    planCacheOrder.clear();
    mapQuestIndexes.clear();
}

void TouchPlanCache(uint32_t questId)
{
    planCacheOrder.remove(questId);
    planCacheOrder.push_front(questId);
}

std::shared_ptr<QuestPlanData const> LoadCachedPlan(uint32_t questId)
{
    {
        std::lock_guard<std::mutex> lock(lazyCacheMutex);
        auto const cached = planCache.find(questId);
        if (cached != planCache.end())
        {
            TouchPlanCache(questId);
            return cached->second;
        }
    }
    // World data is immutable; build outside the global cache lock so one slow
    // DB query cannot stall quest selection for every other bot.
    auto built = std::make_shared<QuestPlanData>(LoadQuestPlanData(questId, true));
    std::lock_guard<std::mutex> lock(lazyCacheMutex);
    auto const cached = planCache.find(questId);
    if (cached != planCache.end())
    {
        TouchPlanCache(questId);
        return cached->second;
    }
    if (planCacheOrder.size() >= MaxPlanCacheEntries)
    {
        uint32_t const evicted = planCacheOrder.back();
        planCacheOrder.pop_back();
        planCache.erase(evicted);
    }
    planCacheOrder.push_front(questId);
    planCache.emplace(questId, built);
    return built;
}

bool QuickQuestAllowed(Player& bot, Quest const& quest)
{
    if (!SupportedQuestTemplate(quest, true))
        return false;
    int32_t const level = bot.GetLevel();
    int32_t const questLevel = quest.GetQuestLevel() > 0 ? quest.GetQuestLevel() : level;
    int32_t const lowDiff = sWorld ? sWorld->getIntConfig(CONFIG_QUEST_LOW_LEVEL_HIDE_DIFF) : 4;
    if (level > questLevel + lowDiff)
        return false;
    QuestStatus const status = bot.GetQuestStatus(quest.GetQuestId());
    if (status == QUEST_STATUS_FAILED || status == QUEST_STATUS_REWARDED)
        return false;
    if (status == QUEST_STATUS_NONE)
    {
        if (quest.GetQuestType() != 0 || level + MaxQuestLevelsAboveBot < questLevel)
            return false;
        if (!bot.CanTakeQuest(&quest, false) || !bot.SatisfyQuestLog(false))
            return false;
    }
    return true;
}

void AppendDiscoveredQuests(Player& bot, std::vector<uint32_t>& candidates)
{
    for (uint16 slot = 0; slot < MAX_QUEST_LOG_SIZE; ++slot)
    {
        uint32_t const questId = bot.GetQuestSlotQuestId(slot);
        if (questId)
            candidates.push_back(questId);
    }
    if (!bot.IsInWorld() || bot.IsDuringRemoveFromWorld())
        return;
    Map* map = bot.GetMap();
    if (!map)
        return;

    std::vector<std::pair<double, uint32_t>> nearbyEntries;
    double const radius = double(GetScheduleSettings().questDiscoveryRadius);
    double const radiusSquared = radius * radius;
    for (auto const& entry : map->GetCreatureBySpawnIdStore())
    {
        Creature* creature = entry.second;
        if (!creature || !creature->IsInWorld() || creature->GetMap() != map || !creature->IsAlive() ||
            creature->IsInCombat() || creature->IsHostileTo(&bot) ||
            !(creature->GetPhaseMask() & bot.GetPhaseMask()))
            continue;
        double const dx = double(creature->GetPositionX()) - bot.GetPositionX();
        double const dy = double(creature->GetPositionY()) - bot.GetPositionY();
        double const dz = double(creature->GetPositionZ()) - bot.GetPositionZ();
        double const distance = dx * dx + dy * dy + dz * dz;
        if (!std::isfinite(distance) || distance > radiusSquared)
            continue;
        auto const offered = sObjectMgr->GetCreatureQuestRelations(creature->GetEntry());
        if (offered.begin() == offered.end())
            continue;
        nearbyEntries.emplace_back(distance, creature->GetEntry());
    }
    std::sort(nearbyEntries.begin(), nearbyEntries.end(), [](auto const& left, auto const& right)
    {
        if (left.first != right.first)
            return left.first < right.first;
        return left.second < right.second;
    });

    std::vector<uint32_t> discovered;
    {
        std::lock_guard<std::mutex> lock(lazyCacheMutex);
        auto mapIt = mapQuestIndexes.find(bot.GetMapId());
        if (mapIt == mapQuestIndexes.end())
        {
            if (mapQuestIndexes.size() >= MaxMapIndexes)
                mapQuestIndexes.erase(mapQuestIndexes.begin());
            mapIt = mapQuestIndexes.emplace(bot.GetMapId(),
                std::unordered_map<uint32_t, std::vector<uint32_t>>{}).first;
        }
        auto& mapIndex = mapIt->second;
        std::unordered_set<uint32_t> seenEntries;
        for (auto const& [distance, entryId] : nearbyEntries)
        {
            (void)distance;
            if (seenEntries.size() >= MaxDiscoveredGiverEntries)
                break;
            if (!seenEntries.insert(entryId).second)
                continue;
            auto it = mapIndex.find(entryId);
            if (it == mapIndex.end())
            {
                std::vector<uint32_t> offered;
                for (uint32_t questId : sObjectMgr->GetCreatureQuestRelations(entryId))
                    if (sObjectMgr->GetQuestTemplate(questId))
                        offered.push_back(questId);
                std::sort(offered.begin(), offered.end());
                offered.erase(std::unique(offered.begin(), offered.end()), offered.end());
                if (mapIndex.size() >= MaxMapIndexEntries)
                    mapIndex.clear();
                it = mapIndex.emplace(entryId, std::move(offered)).first;
            }
            for (uint32_t questId : it->second)
                discovered.push_back(questId);
        }
    }
    std::unordered_set<uint32_t> seenQuests;
    std::vector<uint32_t> nearest;
    nearest.reserve(MaxDiscoveredQuests);
    for (uint32_t questId : discovered)
        if (seenQuests.insert(questId).second)
        {
            nearest.push_back(questId);
            if (nearest.size() >= MaxDiscoveredQuests)
                break;
        }
    candidates.insert(candidates.end(), nearest.begin(), nearest.end());
}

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
    if (plan.stage == QuestPlanStage::Hunt || plan.stage == QuestPlanStage::Interact ||
        plan.stage == QuestPlanStage::Explore || plan.stage == QuestPlanStage::Talk)
    {
        double best = std::numeric_limits<double>::infinity();
        for (QuestObjectivePlan const& objective : plan.objectives)
            if (objective.remaining && objective.candidate)
                best = std::min(best, DistanceSquared(*objective.candidate, player));
        if (std::isfinite(best))
            return best;
    }
    return plan.stage == QuestPlanStage::AwaitCompletion ? 0.0 :
        std::numeric_limits<double>::infinity();
}

double PlanMaxDistanceSquared(QuestPlan const& plan, QuestPlayerSnapshot const& player)
{
    if (plan.stage == QuestPlanStage::Acquire)
        return plan.starter ? DistanceSquared(*plan.starter, player) : 0.0;
    if (plan.stage == QuestPlanStage::TurnIn)
        return plan.ender ? DistanceSquared(*plan.ender, player) : 0.0;
    double worst = 0.0;
    for (QuestObjectivePlan const& objective : plan.objectives)
        if (objective.remaining && objective.candidate)
            worst = std::max(worst, DistanceSquared(*objective.candidate, player));
    return worst;
}

QuestStarterRoute StarterRoute(Player const& bot, uint32_t quest, QuestSpawn const& starter)
{
    return {quest, starter.guid, starter.mapId, bot.GetInstanceId(), bot.GetPhaseMask()};
}

QuestPlanData const* SelectCatalog(Player& bot, QuestAcquireHistory const& history,
    std::optional<QuestSpawn>& selectedStarter, char const*& reason,
    std::shared_ptr<QuestPlanData const>& owner)
{
    owner.reset();
    std::vector<uint32_t> candidateIds;
    if (autoDiscover)
        AppendDiscoveredQuests(bot, candidateIds);
    else
    {
        auto const mapQuests = catalogsByMap.find(bot.GetMapId());
        if (mapQuests == catalogsByMap.end())
        {
            reason = "no-eligible-candidate";
            return nullptr;
        }
        candidateIds = mapQuests->second;
    }
    std::vector<ScheduledQuestCandidate> candidates;
    candidates.reserve(candidateIds.size());
    std::map<uint32_t, QuestSpawn> starters;
    std::unordered_map<uint32_t, std::shared_ptr<QuestPlanData const>> lazyPlans;
    uint32_t const now = getMSTime();
    bool activeQuest = false;
    bool deferred = false;
    bool outsideDistance = false;
    double const maxDistance = double(GetScheduleSettings().questMaxDistance);
    double const maxDistanceSquared = maxDistance * maxDistance;
    for (uint32_t questId : candidateIds)
    {
        if (history.Blocked(questId, now))
            continue;
        QuestPlanData const* data = nullptr;
        if (autoDiscover)
        {
            Quest const* quest = sObjectMgr->GetQuestTemplate(questId);
            if (!quest || !QuickQuestAllowed(bot, *quest))
                continue;
            auto plan = LoadCachedPlan(questId);
            if (!plan || plan->error != QuestPlanReason::None)
                continue;
            data = plan.get();
            lazyPlans.emplace(questId, std::move(plan));
        }
        else
        {
            auto const catalog = catalogs.find(questId);
            if (catalog == catalogs.end())
                continue;
            data = &catalog->second;
        }
        QuestPlayerSnapshot const player = ReadQuestPlayer(*data, bot);
        QuestPlan plan = BuildQuestPlan(*data, player);
        if (plan.stage == QuestPlanStage::Rejected || plan.stage == QuestPlanStage::Done)
            continue;
        if (plan.stage == QuestPlanStage::Acquire)
        {
            std::unordered_set<uint32_t> excluded;
            while (plan.starter && history.Remaining(StarterRoute(bot, questId, *plan.starter),
                std::sqrt(DistanceSquared(*plan.starter, player)), now))
            {
                excluded.insert(plan.starter->guid);
                plan.starter = FindNearestQuestSpawn(data->starters, player, &excluded);
                deferred = true;
            }
            if (!plan.starter)
                continue;
        }
        if (plan.stage != QuestPlanStage::AwaitCompletion &&
            PlanMaxDistanceSquared(plan, player) > maxDistanceSquared)
        {
            outsideDistance = true;
            continue;
        }
        if (player.progress == QuestProgress::Active || player.progress == QuestProgress::Complete)
            activeQuest = true;
        if (plan.stage == QuestPlanStage::Acquire)
            starters.emplace(questId, *plan.starter);
        candidates.push_back({questId, plan.stage, PlanDistanceSquared(plan, player)});
    }
    std::optional<uint32_t> const selected = SelectScheduledQuest(candidates, !activeQuest);
    if (!selected)
    {
        reason = activeQuest ? "active-unplannable" : deferred ? "acquire-route-backoff" :
            outsideDistance ? "outside-distance-limit" : "no-eligible-candidate";
        return nullptr;
    }
    if (auto starter = starters.find(*selected); starter != starters.end())
        selectedStarter = starter->second;
    if (autoDiscover)
    {
        auto const it = lazyPlans.find(*selected);
        if (it == lazyPlans.end())
        {
            reason = "catalog-missing";
            return nullptr;
        }
        owner = it->second;
        reason = "selected";
        return owner.get();
    }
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
        std::shared_ptr<QuestPlanData const> selectedOwner;
        QuestPlanData const* data = bot ? SelectCatalog(*bot, _history, _starter, selection, selectedOwner) : nullptr;
        _ownedData = std::move(selectedOwner);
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
        _inner = MakeQuestExecutor(ai, *data, _starter, true);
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
            _history.Failed(_questId, getMSTime(), GetScheduleSettings().outingCooldownMs);
            TC_LOG_INFO("playerbots.botlife", "BotLife scheduled-quest guid={} quest={} event=budget-expired elapsed_ms={}",
                ai.GetBot() ? ai.GetBot()->GetGUID().GetCounter() : 0, _questId, _elapsed);
            return _result = ActivityResult::Failed;
        }
        ActivityResult const result = _inner->Update(ai, elapsed);
        if (result == ActivityResult::Completed)
        {
            _history.Accepted(_questId);
            _history.Succeeded(_questId);
        }
        if (result == ActivityResult::Failed)
        {
            _history.Failed(_questId, getMSTime(), GetScheduleSettings().outingCooldownMs);
            TC_LOG_INFO("playerbots.botlife", "BotLife scheduled-quest guid={} quest={} event=fail reason={}",
                ai.GetBot() ? ai.GetBot()->GetGUID().GetCounter() : 0, _questId,
                _inner->FailureReason() ? _inner->FailureReason() : "unknown");
        }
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
        _ownedData.reset();
    }

    bool ControlsMovement() const override { return _inner && _inner->ControlsMovement(); }
    bool HoldsNonCombat() const override { return _inner && _inner->HoldsNonCombat(); }

private:
    QuestAcquireHistory& _history;
    std::shared_ptr<QuestPlanData const> _ownedData;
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
    ClearLazyCaches();
    configuredQuests.clear();
    catalogs.clear();
    catalogsByMap.clear();
    enabled = false;
    autoDiscover = false;
    if (!IsSchedulerEnabled())
        return;

    std::string const list = sConfigMgr->GetStringDefault("AiPlayerbot.BotLife.Scheduler.QuestIds", "");
    std::string_view const trimmed = Trim(list);
    if (trimmed.empty() || trimmed == "*")
    {
        autoDiscover = true;
        enabled = true;
        return;
    }

    std::set<uint32_t> unique;
    for (std::string_view raw : Trinity::Tokenize(list, ',', false))
    {
        std::string_view const token = Trim(raw);
        if (token == "*")
        {
            TC_LOG_ERROR("server.loading", "BotLife scheduled quest catalog rejected: '*' cannot be combined with quest ids");
            configuredQuests.clear();
            return;
        }
        uint32_t questId = 0;
        auto const parsed = std::from_chars(token.data(), token.data() + token.size(), questId);
        if (token.empty() || parsed.ec != std::errc() || parsed.ptr != token.data() + token.size() || !questId)
        {
            TC_LOG_ERROR("server.loading", "BotLife scheduled quest catalog rejected: invalid QuestIds token '{}'", raw);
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
    ClearLazyCaches();
    catalogs.clear();
    catalogsByMap.clear();
    if (autoDiscover)
    {
        TC_LOG_INFO("server.loading",
            "BotLife scheduled quest discovery mode=auto plan_cache={} map_cache={} map_entries={} radius={}",
            MaxPlanCacheEntries, MaxMapIndexes, MaxMapIndexEntries, GetScheduleSettings().questDiscoveryRadius);
        return;
    }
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

bool IsScheduledQuestEnabled() { return IsSchedulerEnabled() && (autoDiscover || (enabled && !catalogs.empty())); }

ActivityContext::ExecutorFactory CreateScheduledExecutorFactory()
{
    // Each activity context owns its factory for the lifetime of one bot.
    return [history = QuestAcquireHistory{}](ActivityType activity, uint32_t duration) mutable -> std::unique_ptr<ActivityExecutor>
    {
        if (activity == ActivityType::Quest && IsScheduledQuestEnabled())
            return std::make_unique<ScheduledQuestExecutor>(duration, history);
        if (IsSchedulerEnabled() && (activity == ActivityType::Town || activity == ActivityType::Leisure))
            return CreateServiceExecutor(activity, duration,
                activity == ActivityType::Leisure && GetScheduleSettings().leisureEmote);
        if (IsSchedulerEnabled() && activity == ActivityType::Walk)
            return CreateWalkExecutor(duration);
        if (IsSchedulerEnabled() && IsGroupQueueActivity(activity))
            return CreateGroupQueueExecutor(activity, duration);
        return CreateExecutor(activity, duration);
    };
}
}
