#include "BotLifeQuestRun.h"
#include "BotLifeQuestExecutor.h"
#include "BotLifeConfig.h"
#include "BotLifeQuestData.h"
#include "BotLifeQuestRoster.h"

#include "Config.h"
#include "DBCStores.h"
#include "Log.h"
#include "ObjectGuid.h"
#include "MoveSpline.h"
#include "ObjectAccessor.h"
#include "ObjectMgr.h"
#include "PlayerAreaTrigger.h"
#include "Playerbots.h"
#include "WorldSession.h"
#include "Player.h"
#include "PlayerbotAI.h"

namespace BotLife
{
namespace
{
struct ExploreRun
{
    uint32 botGuid, questId, areaId;
    std::optional<uint32> outsideSpline;
};

std::vector<ExploreRun> exploreRuns;
bool enabled = false;
std::map<uint32_t, uint32_t> roster;
std::map<uint32_t, QuestPlanData> catalogs; // Startup-only, immutable during AI updates.
}

void LoadQuestRunConfig()
{
    enabled = false;
    roster.clear();
    if (!sConfigMgr->GetBoolDefault("AiPlayerbot.BotLife.QuestRun.Enabled", false))
        return;
    int32 const guid = sConfigMgr->GetIntDefault("AiPlayerbot.BotLife.QuestRun.BotGuid", 0);
    int32 const quest = sConfigMgr->GetIntDefault("AiPlayerbot.BotLife.QuestRun.QuestId", 0);
    std::string const pairs = sConfigMgr->GetStringDefault("AiPlayerbot.BotLife.QuestRun.Assignments", "");
    if (pairs.empty() && guid > 0 && quest > 0)
        roster.emplace(uint32(guid), uint32(quest));
    else if (!pairs.empty() && guid == 0 && quest == 0)
        roster = ParseQuestRoster(pairs);
    bool matching = !roster.empty() && roster.size() == EligibleBotCount();
    for (auto const& [id, unused] : roster)
        matching = matching && IsEligibleBot(id);
    if (!matching || sConfigMgr->GetBoolDefault("AiPlayerbot.BotLife.TravelTest.Enabled", false) ||
        sConfigMgr->GetBoolDefault("AiPlayerbot.BotLife.QuestPlan.Enabled", false) ||
        sConfigMgr->GetBoolDefault("AiPlayerbot.BotLife.QuestAcquire.Enabled", false))
    {
        roster.clear();
        TC_LOG_ERROR("server.loading", "BotLife QuestRun rejected: require 1..10 explicit assignments matching the exact allowlist, no mixed legacy IDs and all other single-run modes disabled");
        return;
    }
    enabled = true;
}

void InitializeQuestRunData()
{
    if (!enabled)
        return;
    catalogs.clear();
    exploreRuns.clear();
    for (auto const& [guid, quest] : roster)
    {
        auto const [it, inserted] = catalogs.try_emplace(quest);
        if (inserted)
            it->second = LoadQuestPlanData(quest, true);
        if (it->second.error == QuestPlanReason::None && it->second.HasExploreObjective())
            exploreRuns.push_back(ExploreRun{guid, quest, it->second.objectives.front().candidates.front().entry, std::nullopt});
        TC_LOG_WARN("server.loading", "BotLife one-shot QuestRun guid={} quest={} catalog={}; native acceptance, combat and turn-in enabled",
            guid, quest, ToString(it->second.error));
    }
}

void ObserveQuestRunExplore()
{
    // Run after the map updates, on the same world thread as ordinary area-trigger events.
    for (auto& run : exploreRuns)
    {
        Player* bot = ObjectAccessor::FindConnectedPlayer(ObjectGuid::Create<HighGuid::Player>(run.botGuid));
        PlayerbotAI* ai = bot ? GET_PLAYERBOT_AI(bot) : nullptr;
        auto const* area = sAreaTriggerStore.LookupEntry(run.areaId);
        if (!IsEnabled() || !IsEligibleBot(run.botGuid) || !ai || ai->HasRealPlayerMaster() || ai->IsRealPlayer() ||
            !bot->GetSession() || !bot->GetSession()->IsBot() || bot->GetSession()->isLogingOut() ||
            !bot->IsInWorld() || bot->IsDuringRemoveFromWorld() || !bot->IsAlive() || bot->IsBeingTeleported() ||
            bot->IsInFlight() || bot->GetTransport() || bot->GetVehicle() || !area || bot->GetMapId() != area->ContinentID ||
            bot->GetQuestStatus(run.questId) != QUEST_STATUS_INCOMPLETE)
        {
            run.outsideSpline.reset();
            continue;
        }

        if (!bot->IsInAreaTrigger(area))
        {
            run.outsideSpline.reset();
            if (!bot->movespline->Finalized())
                run.outsideSpline = bot->movespline->GetId();
            continue;
        }

        bool const crossed = run.outsideSpline && *run.outsideSpline == bot->movespline->GetId();
        run.outsideSpline.reset();
        auto const* quests = sObjectMgr->GetQuestsForAreaTrigger(run.areaId);
        if (crossed && quests && quests->count(run.questId))
        {
            TC_LOG_INFO("playerbots.botlife", "BotLife quest-run guid={} quest={} event=area-entry trigger={} spline={} pos=({},{},{})",
                run.botGuid, run.questId, run.areaId, bot->movespline->GetId(), bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ());
            ProcessPlayerAreaTrigger(bot, run.areaId, true);
        }
    }
}

bool IsQuestRunEnabled() { return enabled; }
uint32_t GetQuestRunBotGuid() { return enabled && roster.size() == 1 ? roster.begin()->first : 0; }

std::vector<uint32_t> GetQuestRunBotGuids()
{
    std::vector<uint32_t> guids;
    if (enabled && roster.size() == EligibleBotCount())
        for (auto const& [guid, quest] : roster)
        {
            if (!IsEligibleBot(guid))
                return {};
            guids.push_back(guid);
        }
    return guids;
}

std::unique_ptr<ActivityExecutor> CreateQuestRunExecutor(PlayerbotAI& ai)
{
    if (!enabled || !ai.GetBot() || GetQuestRunBotGuids().empty())
        return nullptr;
    auto const it = roster.find(ai.GetBot()->GetGUID().GetCounter());
    if (it == roster.end())
        return nullptr;
    auto const catalog = catalogs.find(it->second);
    return catalog == catalogs.end() ? nullptr : MakeQuestExecutor(ai, catalog->second);
}
}
