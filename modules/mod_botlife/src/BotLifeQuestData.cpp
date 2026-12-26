#include "BotLifeQuestData.h"
#include "BotLifeQuestObject.h"

#include <algorithm>
#include <cmath>
#include <set>
#include <string>

#include "Creature.h"
#include "DatabaseEnv.h"
#include "DBCStores.h"
#include "GameObject.h"
#include "Map.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "QuestDef.h"

namespace BotLife
{
namespace
{
QuestObjectiveKind ObjectiveKind(uint8 type)
{
    if (type == QUEST_OBJECTIVE_AREATRIGGER)
        return QuestObjectiveKind::Explore;
    if (type == QUEST_OBJECTIVE_ITEM)
        return QuestObjectiveKind::Loot;
    if (type == QUEST_OBJECTIVE_GAMEOBJECT)
        return QuestObjectiveKind::GameObject;
    if (type == QUEST_OBJECTIVE_TALKTO)
        return QuestObjectiveKind::Talk;
    return QuestObjectiveKind::Kill;
}

uint32 RequiredAmount(QuestObjective const& objective)
{
    return objective.Type == QUEST_OBJECTIVE_AREATRIGGER ? 1 : uint32(objective.Amount);
}

bool Supported(Quest const& quest, bool allowSoloObjective = false)
{
    bool const explore = allowSoloObjective && quest.GetObjectives().size() == 1 &&
        quest.GetObjectives().front().Type == QUEST_OBJECTIVE_AREATRIGGER;
    uint32 const unsupportedFlags = QUEST_FLAGS_TRACKING_EVENT |
        QUEST_FLAGS_DAILY | QUEST_FLAGS_WEEKLY | QUEST_FLAGS_AUTO_COMPLETE | QUEST_FLAGS_AUTO_ACCEPT |
        QUEST_FLAGS_AUTO_SUBMIT | QUEST_FLAGS_AUTO_TAKE | QUEST_FLAGS_FLAGS_PVP;
    if (quest.IsUnavailable() || quest.IsTurnIn() || quest.IsSeasonal() ||
        (explore ? quest.GetSpecialFlags() != QUEST_SPECIAL_FLAGS_EXPLORATION_OR_EVENT :
            (quest.GetSpecialFlags() || (quest.GetFlags() & QUEST_FLAGS_COMPLETION_AREA_TRIGGER))) ||
        (quest.GetFlags() & unsupportedFlags) || quest.GetFlagsEx() || quest.GetLimitTime() ||
        quest.GetSrcItemId() || quest.GetSrcSpell() || quest.GetScriptId() ||
        quest.GetSuggestedPlayers() > 1 || quest.GetQuestInfoID() != 0 || // No special QuestInfo category.
        quest.GetObjectives().size() > QUEST_OBJECTIVES_COUNT)
        return false;
    if (explore)
    {
        QuestObjective const& objective = quest.GetObjectives().front();
        return objective.ID && !objective.ObjectID && !objective.Flags &&
            (objective.Amount == 0 || objective.Amount == 1) &&
            objective.StorageIndex >= 0 && objective.StorageIndex < MAX_QUEST_COUNTS;
    }
    std::set<uint32> ids;
    std::set<int8> slots;
    for (QuestObjective const& objective : quest.GetObjectives())
    {
        bool const kill = objective.Type == QUEST_OBJECTIVE_MONSTER;
        bool const item = allowSoloObjective && objective.Type == QUEST_OBJECTIVE_ITEM;
        // A GOOBER activation grants one native quest credit per use.
        bool const object = allowSoloObjective && objective.Type == QUEST_OBJECTIVE_GAMEOBJECT && objective.Amount == 1;
        bool const talk = allowSoloObjective && objective.Type == QUEST_OBJECTIVE_TALKTO;
        if ((!kill && !item && !object && !talk) || !objective.ID || objective.ObjectID <= 0 ||
            objective.Amount <= 0 || objective.Flags || objective.StorageIndex < 0 ||
            objective.StorageIndex >= QUEST_OBJECTIVES_COUNT || !ids.insert(objective.ID).second ||
            !slots.insert(objective.StorageIndex).second)
            return false;
    }
    return true;
}

bool LoadExploreCandidate(QuestPlanData& data)
{
    // This core relates quests to trigger IDs, independently of the objective's ObjectID.
    auto& candidates = data.objectives.front().candidates;
    for (uint32 id = 0; id < sAreaTriggerStore.GetNumRows(); ++id)
    {
        auto const* quests = sObjectMgr->GetQuestsForAreaTrigger(id);
        if (!quests || !quests->count(data.questId))
            continue;
        AreaTriggerEntry const* area = sAreaTriggerStore.LookupEntry(id);
        MapEntry const* map = area ? sMapStore.LookupEntry(area->ContinentID) : nullptr;
        if (!candidates.empty() || !map || map->Instanceable() || area->ShapeType != 0 ||
            !std::isfinite(area->Radius) || area->Radius <= 0 ||
            area->PhaseID || area->PhaseGroupID || area->PhaseUseFlags ||
            !Trinity::IsValidMapCoord(area->Pos.X, area->Pos.Y, area->Pos.Z) ||
            sObjectMgr->GetAreaTrigger(id) || sObjectMgr->IsTavernAreaTrigger(id) || sObjectMgr->GetQuestGiverForAreaTrigger(id))
            return false;
        candidates.push_back({id, id, area->ContinentID, ~uint32(0), area->Pos.X, area->Pos.Y, area->Pos.Z});
    }
    return !candidates.empty();
}

bool LoadObjectCandidates(QuestPlanData& data, QuestObjectiveData& objective, size_t& totalCandidates)
{
    GameObjectTemplate const* info = sObjectMgr->GetGameObjectTemplate(objective.entry);
    if (!info || !IsSupportedQuestObject(*info, data.questId))
        return false;

    QueryResult rows = WorldDatabase.PQuery(
        "SELECT g.guid FROM gameobject g WHERE g.id={} "
        "AND NOT EXISTS (SELECT 1 FROM game_event_gameobject e WHERE e.guid=g.guid) "
        "AND NOT EXISTS (SELECT 1 FROM pool_gameobject p WHERE p.guid=g.guid) LIMIT 4097", objective.entry);
    if (!rows)
        return true;
    if (rows->GetRowCount() > 4096 ||
        totalCandidates + rows->GetRowCount() > 4096)
    {
        data.error = QuestPlanReason::DataLimit;
        return false;
    }
    do
    {
        uint32 const guid = rows->Fetch()[0].GetUInt32();
        GameObjectData const* spawn = sObjectMgr->GetGOData(guid);
        if (!spawn || spawn->id != objective.entry || spawn->phaseid || spawn->phaseGroup || !spawn->phaseMask ||
            !(spawn->spawnMask & 1) || spawn->ScriptId || spawn->gameEventId || spawn->spawntimesecs < 0 ||
            spawn->go_state != GO_STATE_READY)
            continue;
        MapEntry const* map = sMapStore.LookupEntry(spawn->mapid);
        if (!map || map->Instanceable() || !Trinity::IsValidMapCoord(spawn->posX, spawn->posY, spawn->posZ))
            continue;
        objective.candidates.push_back({guid, spawn->id, spawn->mapid, spawn->phaseMask,
            spawn->posX, spawn->posY, spawn->posZ});
        ++totalCandidates;
    } while (rows->NextRow());
    return true;
}
}

bool SupportedQuestTemplate(Quest const& quest, bool allowSoloObjective)
{
    return Supported(quest, allowSoloObjective);
}

QuestPlanData LoadQuestPlanData(uint32_t questId, bool allowSoloObjective)
{
    QuestPlanData data;
    data.questId = questId;
    Quest const* quest = sObjectMgr->GetQuestTemplate(questId);
    if (!quest)
        return data;
    data.title = quest->GetLogTitle();
    data.error = QuestPlanReason::UnsupportedQuest;
    if (!Supported(*quest, allowSoloObjective))
        return data;
    for (QuestObjective const& objective : quest->GetObjectives())
        data.objectives.push_back({objective.ID, uint32(objective.ObjectID), RequiredAmount(objective), {}, ObjectiveKind(objective.Type)});
    data.error = QuestPlanReason::None;
    if (data.HasExploreObjective() && !LoadExploreCandidate(data))
    {
        data.error = QuestPlanReason::UnsupportedQuest;
        return data;
    }
    size_t objectCandidates = 0;
    for (QuestObjectiveData& objective : data.objectives)
        if (objective.kind == QuestObjectiveKind::GameObject && !LoadObjectCandidates(data, objective, objectCandidates))
        {
            if (data.error == QuestPlanReason::None)
                data.error = QuestPlanReason::UnsupportedQuest;
            return data;
        }

    std::set<uint32> starters, enders, gameObjectEnders, entries;
    for (auto const& relation : *sObjectMgr->GetCreatureQuestRelationMapHACK())
        if (relation.second == questId)
            starters.insert(relation.first);
    for (auto const& relation : sObjectMgr->GetCreatureQuestInvolvedRelationReverseBounds(questId))
        enders.insert(relation.second);
    for (auto const& relation : sObjectMgr->GetGOQuestInvolvedRelationReverseBounds(questId))
        gameObjectEnders.insert(relation.second);
    entries.insert(starters.begin(), starters.end());
    entries.insert(enders.begin(), enders.end());
    std::unordered_map<uint32_t, std::set<uint32_t>> sources;
    bool hasKill = false;
    for (QuestObjectiveData const& objective : data.objectives)
    {
        if (objective.kind == QuestObjectiveKind::Kill)
        {
            hasKill = true;
            continue;
        }
        if (objective.kind == QuestObjectiveKind::Talk)
        {
            sources[objective.id].insert(objective.entry);
            entries.insert(objective.entry);
            continue;
        }
        if (objective.kind != QuestObjectiveKind::Loot)
            continue;
        // Index direct quest drops. The live loot view decides what actually rolled.
        if (QueryResult drops = WorldDatabase.PQuery(
            "SELECT DISTINCT t.entry FROM creature_loot_template l "
            "JOIN creature_template t ON t.lootid=l.entry "
            "WHERE l.item={} AND l.ChanceOrQuestChance<0 AND l.mincountOrRef>0 "
            "AND l.groupid=0 AND (l.lootmode=0 OR (l.lootmode & 1)) AND t.rank=0 "
            "AND NOT EXISTS (SELECT 1 FROM conditions k WHERE k.SourceTypeOrReferenceId=1 "
            "AND k.SourceGroup=l.entry AND k.SourceEntry=l.item) LIMIT 257", objective.entry))
        {
            if (drops->GetRowCount() > 256)
            {
                data.error = QuestPlanReason::DataLimit;
                return data;
            }
            do
            {
                uint32 const entry = drops->Fetch()[0].GetUInt32();
                sources[objective.id].insert(entry);
                entries.insert(entry);
            } while (drops->NextRow());
        }
    }
    if (hasKill)
    {
        // Native KillCredit aliases need not have a spawn of their own.
        for (auto const& [entry, creature] : *sObjectMgr->GetCreatureTemplates())
            for (QuestObjectiveData const& objective : data.objectives)
                if (objective.kind == QuestObjectiveKind::Kill &&
                    (entry == objective.entry || std::find(std::begin(creature.KillCredit),
                        std::end(creature.KillCredit), objective.entry) != std::end(creature.KillCredit)))
                {
                    sources[objective.id].insert(entry);
                    entries.insert(entry);
                }
    }
    // Bound lazy plan work; never silently publish a truncated plan.
    if (entries.size() + gameObjectEnders.size() > 256)
    {
        data.error = QuestPlanReason::DataLimit;
        return data;
    }
    if (entries.empty() && gameObjectEnders.empty())
        return data;
    if (!entries.empty())
    {
        std::string ids;
        for (uint32 entry : entries)
            ids += (ids.empty() ? "" : ",") + std::to_string(entry);
        // One bounded startup query; geometry is read from validated ObjectMgr data.
        // Dynamic events/pools and phaseID/groups need a future live resolver.
        QueryResult result = WorldDatabase.PQuery(
            "SELECT c.guid FROM creature c WHERE c.id IN ({}) "
            "AND NOT EXISTS (SELECT 1 FROM game_event_creature e WHERE e.guid=c.guid) "
            "AND NOT EXISTS (SELECT 1 FROM pool_creature p WHERE p.guid=c.guid) LIMIT 4097", ids);
        if (result)
        {
            if (result->GetRowCount() > 4096)
            {
                data.error = QuestPlanReason::DataLimit;
                return data;
            }
            do
            {
                uint32 const guid = result->Fetch()[0].GetUInt32();
                CreatureData const* spawn = sObjectMgr->GetCreatureData(guid);
                if (!spawn || spawn->phaseid || spawn->phaseGroup || !spawn->phaseMask || !(spawn->spawnMask & 1))
                    continue;
                MapEntry const* map = sMapStore.LookupEntry(spawn->mapId);
                if (!map || map->Instanceable() || !Trinity::IsValidMapCoord(spawn->posX, spawn->posY, spawn->posZ))
                    continue;
                QuestSpawn const candidate{guid, spawn->id, spawn->mapId, spawn->phaseMask,
                    spawn->posX, spawn->posY, spawn->posZ};
                if (starters.count(spawn->id))
                    data.starters.push_back(candidate);
                if (enders.count(spawn->id))
                    data.enders.push_back(candidate);
                for (QuestObjectiveData& objective : data.objectives)
                    if (sources[objective.id].count(spawn->id))
                        objective.candidates.push_back(candidate);
            } while (result->NextRow());
        }
    }

    if (!gameObjectEnders.empty())
    {
        std::string ids;
        for (uint32 entry : gameObjectEnders)
            ids += (ids.empty() ? "" : ",") + std::to_string(entry);
        QueryResult result = WorldDatabase.PQuery(
            "SELECT g.guid FROM gameobject g WHERE g.id IN ({}) "
            "AND NOT EXISTS (SELECT 1 FROM game_event_gameobject e WHERE e.guid=g.guid) "
            "AND NOT EXISTS (SELECT 1 FROM pool_gameobject p WHERE p.guid=g.guid) LIMIT 4097", ids);
        if (result)
        {
            if (result->GetRowCount() > 4096)
            {
                data.error = QuestPlanReason::DataLimit;
                return data;
            }
            do
            {
                uint32 const guid = result->Fetch()[0].GetUInt32();
                GameObjectData const* spawn = sObjectMgr->GetGOData(guid);
                if (!spawn || !gameObjectEnders.count(spawn->id) || spawn->phaseid || spawn->phaseGroup ||
                    !spawn->phaseMask || !(spawn->spawnMask & 1) || spawn->gameEventId || spawn->spawntimesecs < 0 ||
                    !sObjectMgr->GetGameObjectTemplate(spawn->id))
                    continue;
                MapEntry const* map = sMapStore.LookupEntry(spawn->mapid);
                if (!map || map->Instanceable() || !Trinity::IsValidMapCoord(spawn->posX, spawn->posY, spawn->posZ))
                    continue;
                data.enders.push_back({guid, spawn->id, spawn->mapid, spawn->phaseMask,
                    spawn->posX, spawn->posY, spawn->posZ, true});
            } while (result->NextRow());
        }
    }
    return data;
}

QuestPlayerSnapshot ReadQuestPlayer(QuestPlanData const& data, Player& player)
{
    QuestPlayerSnapshot snapshot;
    snapshot.validContext = player.IsInWorld() && player.IsAlive() && !player.IsBeingTeleported() &&
        player.GetMap() && !player.GetMap()->Instanceable() && !player.InBattleground() &&
        !player.IsInFlight() && !player.GetTransport() && !player.GetVehicle();
    snapshot.mapId = player.GetMapId();
    snapshot.phaseMask = player.GetPhaseMask();
    snapshot.x = player.GetPositionX();
    snapshot.y = player.GetPositionY();
    snapshot.z = player.GetPositionZ();
    if (!snapshot.validContext || data.error != QuestPlanReason::None)
        return snapshot;
    Quest const* quest = sObjectMgr->GetQuestTemplate(data.questId);
    // No retained core pointers, and fail closed if objectives were reloaded.
    if (!quest || !Supported(*quest, data.HasLootObjective() || data.HasObjectObjective() ||
        data.HasExploreObjective() || data.HasTalkObjective()) ||
        quest->GetObjectives().size() != data.objectives.size())
    {
        snapshot.eligibility = QuestPlanReason::CatalogChanged;
        return snapshot;
    }
    for (size_t i = 0; i < data.objectives.size(); ++i)
    {
        QuestObjective const& objective = quest->GetObjectives()[i];
        QuestObjectiveData const& cached = data.objectives[i];
        if (ObjectiveKind(objective.Type) != cached.kind || objective.ID != cached.id ||
            uint32(objective.ObjectID) != cached.entry || RequiredAmount(objective) != cached.amount)
        {
            snapshot.eligibility = QuestPlanReason::CatalogChanged;
            return snapshot;
        }
        snapshot.counters[objective.ID] = player.GetQuestObjectiveCounter(objective.ID);
    }
    switch (player.GetQuestStatus(data.questId))
    {
        case QUEST_STATUS_INCOMPLETE: snapshot.progress = QuestProgress::Active; break;
        case QUEST_STATUS_COMPLETE: snapshot.progress = QuestProgress::Complete; break;
        case QUEST_STATUS_FAILED: snapshot.progress = QuestProgress::Failed; break;
        case QUEST_STATUS_REWARDED: snapshot.progress = QuestProgress::Rewarded; break;
        default: snapshot.progress = QuestProgress::NotTaken; break;
    }
    // Delivery quests have no objective rows. Only the core can mark them ready for turn-in.
    if (data.objectives.empty() &&
        (snapshot.progress == QuestProgress::NotTaken || snapshot.progress == QuestProgress::Active))
    {
        snapshot.eligibility = QuestPlanReason::UnsupportedQuest;
        return snapshot;
    }
    if (snapshot.progress != QuestProgress::NotTaken)
        return snapshot;
    if (!Quest::IsTakingQuestEnabled(data.questId))
        snapshot.eligibility = QuestPlanReason::QuestDisabled;
    else if (!player.SatisfyQuestLevel(quest, false))
        snapshot.eligibility = QuestPlanReason::Level;
    else if (!player.SatisfyQuestRace(quest, false) || !player.SatisfyQuestClass(quest, false))
        snapshot.eligibility = QuestPlanReason::RaceOrClass;
    else if (!player.SatisfyQuestDependentQuests(quest, false))
        snapshot.eligibility = QuestPlanReason::Prerequisites;
    else if (!player.CanTakeQuest(quest, false))
        snapshot.eligibility = QuestPlanReason::NativeEligibility;
    // CanAddQuest(false) can still send inventory errors; no source item is supported here.
    else if (!player.SatisfyQuestLog(false))
        snapshot.eligibility = QuestPlanReason::QuestLogFull;
    return snapshot;
}
}
