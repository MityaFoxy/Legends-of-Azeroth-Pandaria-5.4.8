#ifndef TRINITY_PLAYER_AREA_TRIGGER_H
#define TRINITY_PLAYER_AREA_TRIGGER_H

#include "Define.h"

class Player;

// Process an observed boundary crossing through the native location, script and quest checks.
TC_GAME_API void ProcessPlayerAreaTrigger(Player* player, uint32 areaTriggerId, bool entered);

#endif
