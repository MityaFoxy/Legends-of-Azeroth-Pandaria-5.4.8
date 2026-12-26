#include "BotLifeQuestLoot.h"

#include "Creature.h"
#include "LootMgr.h"
#include "LootPackets.h"
#include "Map.h"
#include "Player.h"
#include "WorldSession.h"
#include <algorithm>
#include <limits>

namespace BotLife
{
Creature* FindQuestCorpse(Player& bot, ObjectGuid guid, QuestSpawn const& target)
{
    if (!guid || !bot.IsInWorld() || bot.IsDuringRemoveFromWorld() || target.mapId != bot.GetMapId())
        return nullptr;
    Creature* corpse = bot.GetMap()->GetCreature(guid);
    if (!corpse || !corpse->IsInWorld() || corpse->IsAlive() || corpse->GetSpawnId() != target.guid ||
        corpse->GetEntry() != target.entry || !(corpse->GetPhaseMask() & bot.GetPhaseMask()))
        return nullptr;
    return corpse;
}

char const* TryLootQuestItem(Player& bot, Creature& corpse, QuestPlanData const& data)
{
    if (bot.GetQuestStatus(data.questId) != QUEST_STATUS_INCOMPLETE)
        return "loot-objective-inactive";
    bool anyActive = false;
    for (QuestObjectiveData const& objective : data.objectives)
        if (objective.kind == QuestObjectiveKind::Loot &&
            bot.GetQuestObjectiveCounter(objective.id) < objective.amount)
        {
            anyActive = true;
            break;
        }
    if (!anyActive)
        return "loot-objective-inactive";
    if (!bot.GetSession() || !bot.IsAlive() || bot.GetGroup() || bot.IsInCombat() || bot.IsMounted() ||
        bot.HasUnitState(UNIT_STATE_ROOT | UNIT_STATE_STUNNED | UNIT_STATE_LOST_CONTROL) ||
        bot.IsNonMeleeSpellCasted(false) || !bot.GetLootView().empty())
        return "loot-interaction-blocked";
    if (!corpse.HasNormalLootMode() || corpse.GetLootRecipient() != &bot || !bot.IsAllowedToLoot(&corpse))
        return "loot-not-owned";
    if (!bot.IsWithinDistInMap(&corpse, INTERACTION_DISTANCE) || !bot.IsWithinLOSInMap(&corpse))
        return "loot-out-of-range";

    ObjectGuid const corpseGuid = corpse.GetGUID();
    bot.SendLoot(corpseGuid, LOOT_CORPSE);
    auto const& view = bot.GetLootView();
    auto const opened = std::find_if(view.begin(), view.end(), [corpseGuid](auto const& entry)
    {
        return entry.second == corpseGuid;
    });
    if (opened == view.end())
        return "loot-view-refused";
    ObjectGuid const viewGuid = opened->first;

    char const* reason = "loot-item-not-available";
    bool looted = false;
    if (view.size() == 1)
    {
        Loot& loot = corpse.loot;
        uint32 const slots = std::min<uint32>(loot.GetMaxSlotInLootFor(&bot), std::numeric_limits<uint8>::max() + 1u);
        for (uint32 slot = 0; slot < slots; ++slot)
        {
            QuestItem* questItem = nullptr;
            LootItem const* item = loot.LootItemInSlot(slot, &bot, &questItem);
            if (!item || !questItem)
                continue;
            QuestObjectiveData const* matching = nullptr;
            for (QuestObjectiveData const& objective : data.objectives)
                if (objective.kind == QuestObjectiveKind::Loot && objective.entry == item->itemid &&
                    bot.GetQuestObjectiveCounter(objective.id) < objective.amount)
                {
                    matching = &objective;
                    break;
                }
            if (!matching)
                continue;
            ItemPosCountVec dest;
            if (bot.CanStoreNewItem(NULL_BAG, NULL_SLOT, dest, item->itemid, item->count) != EQUIP_ERR_OK)
            {
                reason = "loot-storage-refused";
                break;
            }
            uint32 const before = bot.GetQuestObjectiveCounter(matching->id);
            WorldPackets::Loot::LootItem request(WorldPacket(CMSG_AUTOSTORE_LOOT_ITEM, 0));
            request.guids.push_back(viewGuid);
            request.lootSlots.push_back(uint8(slot));
            bot.GetSession()->HandleAutostoreLootItemOpcode(request);
            if (bot.GetQuestObjectiveCounter(matching->id) > before)
                looted = true;
            else
                reason = "loot-no-quest-progress";
        }
    }
    if (looted)
        reason = "looted";

    // Native storage can run hooks. Only the GUID survives across the call.
    WorldPackets::Loot::LootRelease release(WorldPacket(CMSG_LOOT_RELEASE, 0));
    release.Unit = corpseGuid;
    bot.GetSession()->HandleLootReleaseOpcode(release);
    return reason;
}
}
