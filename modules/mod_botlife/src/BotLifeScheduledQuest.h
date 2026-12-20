#ifndef _BOTLIFE_SCHEDULED_QUEST_H
#define _BOTLIFE_SCHEDULED_QUEST_H

#include "BotLife.h"

namespace BotLife
{
void LoadScheduledQuestConfig();
void InitializeScheduledQuestData();
bool IsScheduledQuestEnabled();
ActivityContext::ExecutorFactory CreateScheduledExecutorFactory();
}

#endif
