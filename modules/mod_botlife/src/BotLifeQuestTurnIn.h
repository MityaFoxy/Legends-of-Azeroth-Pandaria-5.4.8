#ifndef _BOTLIFE_QUEST_TURN_IN_H
#define _BOTLIFE_QUEST_TURN_IN_H

#include "BotLifeQuestPlan.h"
class Player;
class GameObject;

namespace BotLife
{
char const* QuestExecutionRejection(Player& bot, QuestPlanData const& data);
GameObject* FindReachableQuestEnder(Player& bot, uint32_t questId, QuestSpawn const& ender);
bool TryTurnInQuest(Player& bot, QuestPlanData const& data, QuestSpawn const& ender, char const*& reason);
}
#endif
