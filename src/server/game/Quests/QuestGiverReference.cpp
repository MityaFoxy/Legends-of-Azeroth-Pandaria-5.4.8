#include "QuestGiverReference.h"
#include "Creature.h"
#include "ObjectAccessor.h"
#include "Player.h"

QuestGiverReference::QuestGiverReference(Object const* giver)
{
    if (!giver)
        return;

    _guid = giver->GetGUID();
    if (WorldObject const* world = giver->ToWorldObject())
    {
        _mapId = world->GetMapId();
        _instanceId = world->GetInstanceId();
        if (Creature const* creature = world->ToCreature())
            _wasAlive = creature->IsAlive();
    }
}

Object* QuestGiverReference::Resolve(Player& player) const
{
    if (_guid.IsEmpty())
        return nullptr;

    if (_guid.IsItem())
    {
        Object* item = ObjectAccessor::GetObjectByTypeMask(player, _guid, TYPEMASK_ITEM);
        return item && !item->IsDestroyedObject() ? item : nullptr;
    }

    if (!player.IsInWorld() || player.GetMapId() != _mapId || player.GetInstanceId() != _instanceId)
        return nullptr;

    Object* object = ObjectAccessor::GetObjectByTypeMask(player, _guid, TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT | TYPEMASK_PLAYER);
    WorldObject* world = Object::ToWorldObject(object);
    if (!world || !world->IsInWorld() || world->IsDestroyedObject() || world->FindMap() != player.FindMap())
        return nullptr;

    if (Creature* creature = world->ToCreature(); _wasAlive && creature && !creature->IsAlive())
        return nullptr;
    return world;
}
