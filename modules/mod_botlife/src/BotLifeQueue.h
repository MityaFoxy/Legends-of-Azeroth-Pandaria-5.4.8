#ifndef _BOTLIFE_QUEUE_H
#define _BOTLIFE_QUEUE_H

#include "BotLife.h"

namespace BotLife
{
bool IsGroupQueueActivity(ActivityType activity);
std::unique_ptr<ActivityExecutor> CreateGroupQueueExecutor(ActivityType activity, uint32_t duration);
}
#endif
