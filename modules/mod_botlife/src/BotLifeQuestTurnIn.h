#ifndef _BOTLIFE_QUEST_TURN_IN_H
#define _BOTLIFE_QUEST_TURN_IN_H

#include "BotLifeQuestPlan.h"
class Player;
class WorldObject;

namespace BotLife
{
char const* QuestExecutionRejection(Player& bot, QuestPlanData const& data);
char const* QuestExecutionRejection(Player& bot, QuestPlanData const& data, QuestPlayerSnapshot const& player);
WorldObject* FindReachableQuestEnder(Player& bot, uint32_t questId, QuestSpawn const& ender, char const*& reason);
bool TryTurnInQuest(Player& bot, QuestPlanData const& data, QuestSpawn const& ender, char const*& reason);
}
#endif
