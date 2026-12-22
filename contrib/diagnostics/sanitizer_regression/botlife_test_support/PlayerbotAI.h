#pragma once

#include "Player.h"

class PlayerbotAI
{
public:
    Player* bot;
    bool playerMaster = false;
    bool untargetableCombatHazard = false;
    uint32_t untargetableCombatHazardElapsedMs = 0;
    Player* GetBot() const { return bot; }
    bool HasRealPlayerMaster() const { return playerMaster; }
    bool HasUntargetableCombatHazard() const { return untargetableCombatHazard; }
    uint32_t GetUntargetableCombatHazardElapsedMs() const { return untargetableCombatHazardElapsedMs; }
};
