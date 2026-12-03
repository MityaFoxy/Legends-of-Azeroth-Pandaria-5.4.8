#include "BotLifeQuestTurnIn.h"
#include "BotLifeQuestData.h"
#include "BotLifeQuestObject.h"

#include "Creature.h"
#include "GameObject.h"
#include "Map.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "QuestDef.h"

namespace BotLife
{
char const* QuestExecutionRejection(Player& bot, QuestPlanData const& data)
{
    if (data.error != QuestPlanReason::None)
        return ToString(data.error);
    QuestPlayerSnapshot const player = ReadQuestPlayer(data, bot);
    if (!player.validContext)
        return "invalid-context";
    if (player.eligibility != QuestPlanReason::None)
        return ToString(player.eligibility);
    Quest const* quest = sObjectMgr->GetQuestTemplate(data.questId);
    if (!quest || sObjectMgr->IsBrokenQuest(data.questId))
        return "missing-or-broken-quest";
    if (bot.GetGroup() || quest->HasFlag(QUEST_FLAGS_PARTY_ACCEPT))
        return "group-quest-unsupported";
    // Reward-choice policy and package rewards require a separate implementation.
    if (quest->GetRewChoiceItemsCount() || quest->GetQuestPackageID())
        return "reward-choice-unsupported";
    if (player.progress == QuestProgress::Failed)
        return "failed-quest";
    return nullptr;
}

GameObject* FindReachableQuestEnder(Player& bot, uint32_t questId, QuestSpawn const& ender)
{
    GameObject* go = FindQuestObject(bot, ender);
    if (!go || !go->hasInvolvedQuest(questId) || !bot.CanInteractWithQuestGiver(go) ||
        QuestObjectApproachRejection(bot, go))
        return nullptr;
    return go;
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
    reason = "ender-context-changed";
    if (ender.mapId != bot.GetMapId() || !(ender.phaseMask & bot.GetPhaseMask()))
        return false;
    WorldObject* questGiver = nullptr;
    reason = "ender-missing-or-unavailable";
    if (ender.isGameObject)
    {
        questGiver = FindReachableQuestEnder(bot, data.questId, ender);
        if (!questGiver)
            return false;
    }
    else
    {
        Creature* npc = bot.GetMap()->GetCreatureBySpawnId(ender.guid);
        if (!npc || !npc->IsInWorld() || !npc->IsAlive() || npc->IsInCombat() || npc->GetEntry() != ender.entry ||
            npc->GetMap() != bot.GetMap() || !(npc->GetPhaseMask() & bot.GetPhaseMask()) || !bot.CanSeeOrDetect(npc))
            return false;
        reason = "ender-interaction-denied";
        if (!npc->hasInvolvedQuest(data.questId) || !bot.CanInteractWithQuestGiver(npc) || !bot.IsWithinLOSInMap(npc))
            return false;
        questGiver = npc;
    }
    Quest const* quest = sObjectMgr->GetQuestTemplate(data.questId);
    reason = "native-reward-denied";
    // The reward-ID overload checks inventory only in this core. Both checks are required.
    if (!quest || !bot.CanRewardQuest(quest, false) || !bot.CanRewardQuest(quest, uint32(0), false))
        return false;
    bot.RewardQuest(quest, 0, questGiver); // Native reward, persistence, scripts and questgiver AI.
    // No live pointer is dereferenced after callbacks.
    reason = "reward-not-confirmed";
    if (!bot.GetQuestRewardStatus(data.questId) || bot.FindQuestSlot(data.questId) < MAX_QUEST_LOG_SIZE)
        return false;
    reason = "rewarded";
    return true;
}
}
