#include "BotLifeQuestTurnIn.h"
#include "BotLifeQuestData.h"
#include "BotLifeQuestObject.h"

#include "Creature.h"
#include "DB2Stores.h"
#include "GameObject.h"
#include "Map.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "QuestDef.h"

namespace BotLife
{
namespace
{
bool HasRewardChoice(Quest const& quest)
{
    for (uint32_t i = 0; i < QUEST_REWARD_CHOICES_COUNT; ++i)
        if (quest.RewardChoiceItemId[i] && quest.RewardChoiceItemCount[i])
            return true;
    return false;
}

bool FindPackageReward(Player& bot, Quest const& quest,
    std::vector<QuestPackageItemEntry const*> const* items, bool filtered, uint32_t& reward)
{
    if (!items)
        return false;
    for (QuestPackageItemEntry const* entry : *items)
    {
        if (!entry || entry->ItemID <= 0 || !entry->ItemQuantity)
            continue;
        uint32_t const item = uint32_t(entry->ItemID);
        if (!sObjectMgr->GetItemTemplate(item))
            continue;
        if (filtered && !bot.CanSelectQuestPackageItem(entry))
            continue;
        if (bot.CanRewardQuest(&quest, item, false))
        {
            reward = item;
            return true;
        }
    }
    return false;
}

bool SelectQuestReward(Player& bot, Quest const& quest, uint32_t& reward)
{
    reward = 0;
    if (uint32_t const package = quest.GetQuestPackageID())
    {
        if (FindPackageReward(bot, quest, sDB2Manager.GetQuestPackageItems(package), true, reward))
            return true;
        return FindPackageReward(bot, quest, sDB2Manager.GetQuestPackageItemsFallback(package), false, reward);
    }
    if (!quest.GetRewChoiceItemsCount())
        return true;
    for (uint32_t i = 0; i < QUEST_REWARD_CHOICES_COUNT; ++i)
    {
        uint32_t const item = quest.RewardChoiceItemId[i];
        if (!item || !quest.RewardChoiceItemCount[i])
            continue;
        if (bot.CanRewardQuest(&quest, item, false))
        {
            reward = item;
            return true;
        }
    }
    return false;
}
}

char const* QuestExecutionRejection(Player& bot, QuestPlanData const& data, QuestPlayerSnapshot const& player)
{
    if (data.error != QuestPlanReason::None)
        return ToString(data.error);
    if (!player.validContext)
        return "invalid-context";
    if (player.eligibility != QuestPlanReason::None)
        return ToString(player.eligibility);
    Quest const* quest = sObjectMgr->GetQuestTemplate(data.questId);
    if (!quest || sObjectMgr->IsBrokenQuest(data.questId))
        return "missing-or-broken-quest";
    if (bot.GetGroup() || quest->HasFlag(QUEST_FLAGS_PARTY_ACCEPT))
        return "group-quest-unsupported";
    if (!quest->GetQuestPackageID() && quest->GetRewChoiceItemsCount() && !HasRewardChoice(*quest))
        return "reward-choice-unavailable";
    if (player.progress == QuestProgress::Failed)
        return "failed-quest";
    return nullptr;
}

char const* QuestExecutionRejection(Player& bot, QuestPlanData const& data)
{
    return QuestExecutionRejection(bot, data, ReadQuestPlayer(data, bot));
}

WorldObject* FindReachableQuestEnder(Player& bot, uint32_t questId, QuestSpawn const& ender, char const*& reason)
{
    reason = "ender-context-changed";
    if (ender.mapId != bot.GetMapId() || !(ender.phaseMask & bot.GetPhaseMask()))
        return nullptr;

    reason = "ender-missing-or-unavailable";
    if (ender.isGameObject)
    {
        GameObject* go = FindQuestObject(bot, ender);
        if (!go || !go->hasInvolvedQuest(questId) || !bot.CanInteractWithQuestGiver(go) ||
            QuestObjectApproachRejection(bot, go))
            return nullptr;
        return go;
    }

    Creature* npc = bot.GetMap()->GetCreatureBySpawnId(ender.guid);
    if (!npc || !npc->IsInWorld() || !npc->IsAlive() || npc->IsInCombat() || npc->GetEntry() != ender.entry ||
        npc->GetMap() != bot.GetMap() || !(npc->GetPhaseMask() & bot.GetPhaseMask()) || !bot.CanSeeOrDetect(npc))
        return nullptr;
    reason = "ender-interaction-denied";
    if (!npc->hasInvolvedQuest(questId) || !bot.CanInteractWithQuestGiver(npc) || !bot.IsWithinLOSInMap(npc))
        return nullptr;
    return npc;
}

bool TryTurnInQuest(Player& bot, QuestPlanData const& data, QuestSpawn const& ender, char const*& reason)
{
    reason = QuestExecutionRejection(bot, data);
    if (reason)
        return false;
    reason = "quest-not-complete-or-already-rewarded";
    if (bot.GetQuestStatus(data.questId) != QUEST_STATUS_COMPLETE || bot.GetQuestRewardStatus(data.questId))
        return false;
    reason = "interaction-in-combat";
    if (bot.IsInCombat())
        return false;
    reason = "interaction-control-blocked";
    if (bot.HasUnitState(UNIT_STATE_ROOT | UNIT_STATE_STUNNED | UNIT_STATE_LOST_CONTROL))
        return false;
    reason = "interaction-cast-active";
    if (bot.IsNonMeleeSpellCasted(false, false, true))
        return false;
    reason = "interaction-autorepeat-active";
    if (bot.IsNonMeleeSpellCasted(false))
        return false;
    WorldObject* questGiver = FindReachableQuestEnder(bot, data.questId, ender, reason);
    if (!questGiver)
        return false;
    Quest const* quest = sObjectMgr->GetQuestTemplate(data.questId);
    reason = "native-reward-denied";
    // The reward-ID overload checks inventory only in this core. Both checks are required.
    if (!quest || !bot.CanRewardQuest(quest, false))
        return false;
    uint32_t reward = 0;
    if (quest->GetQuestPackageID() || quest->GetRewChoiceItemsCount())
    {
        reason = quest->GetQuestPackageID() ? "reward-package-unavailable" : "reward-choice-unavailable";
        if (!SelectQuestReward(bot, *quest, reward))
            return false;
        reason = "native-reward-denied";
    }
    if (!bot.CanRewardQuest(quest, reward, false))
        return false;
    bot.RewardQuest(quest, reward, questGiver); // Native reward, persistence, scripts and questgiver AI.
    // No live pointer is dereferenced after callbacks.
    reason = "reward-not-confirmed";
    if (!bot.GetQuestRewardStatus(data.questId) || bot.FindQuestSlot(data.questId) < MAX_QUEST_LOG_SIZE)
        return false;
    reason = "rewarded";
    return true;
}
}
