#ifndef TRINITY_QUEST_GIVER_REFERENCE_H
#define TRINITY_QUEST_GIVER_REFERENCE_H

#include "ObjectGuid.h"

class Object;
class Player;

// Quest callbacks can move the player or remove the giver. Look it up again
// before continuing the interaction, including when a starting item was consumed.
class TC_GAME_API QuestGiverReference
{
public:
    explicit QuestGiverReference(Object const* giver);
    Object* Resolve(Player& player) const;

private:
    ObjectGuid _guid;
    uint32 _mapId = 0;
    uint32 _instanceId = 0;
    bool _wasAlive = false;
};

#endif
