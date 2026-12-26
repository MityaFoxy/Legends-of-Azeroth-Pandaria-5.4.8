#include "BotLifeQuestObject.h"

#include "DBCStores.h"
#include "GameObject.h"
#include "GameObjectPackets.h"
#include "Map.h"
#include "Player.h"
#include "WorldSession.h"
#include <algorithm>
#include <cmath>

namespace BotLife
{
bool IsSupportedQuestObject(GameObjectTemplate const& info, uint32_t questId)
{
    if (info.type != GAMEOBJECT_TYPE_GOOBER || info.ScriptId || !info.AIName.empty())
        return false;
    auto const& goober = info.goober;
    return (goober.questId <= 0 || uint32(goober.questId) == questId) && !goober.lockId &&
        !goober.eventId && !goober.pageId && !goober.spellId && !goober.linkedTrapId &&
        !goober.gossipID && !goober.WorldStateSetsState && !goober.conditionID1;
}

GameObject* FindQuestObject(Player& bot, QuestSpawn const& target)
{
    if (!bot.IsInWorld() || bot.IsDuringRemoveFromWorld() || target.mapId != bot.GetMapId())
        return nullptr;
    GameObject* object = bot.GetMap()->GetGameObjectBySpawnId(target.guid);
    return object && object->IsInWorld() && object->GetMap() == bot.GetMap() && object->GetEntry() == target.entry &&
        (object->GetPhaseMask() & bot.GetPhaseMask()) && object->isSpawned() ? object : nullptr;
}

char const* QuestObjectApproachRejection(Player& bot, GameObject const* object)
{
    if (!object || !bot.IsInMap(object) || !object->isSpawned())
        return "object-unavailable";
    if (!object->IsAtInteractDistance(&bot))
        return "object-out-of-range";
    if (!bot.CanSeeOrDetect(object, false, true))
        return "object-not-visible";
    if (bot.IsWithinLOSInMap(object))
        return nullptr;

    // A model can occlude a ray to its own base. Check its upper surface
    // with ordinary map LOS, including dynamic collision and the bot's phase.
    auto const* bounds = sGameObjectDisplayInfoStore.LookupEntry(object->GetGOInfo()->displayId);
    float const scale = object->GetObjectScale();
    if (!bounds || !(scale > 0) || !(bounds->maxZ > bounds->minZ))
        return "object-line-of-sight-blocked";
    G3D::Vector3 const origin{object->GetPositionX(),object->GetPositionY(),object->GetPositionZ()};
    G3D::Vector3 const eye{bot.GetPositionX(),bot.GetPositionY(),bot.GetPositionZ() + bot.GetCollisionHeight()};
    auto const rotation = object->GetWorldRotation().toRotationMatrix();
    auto visible = [&](G3D::Vector3 const& point)
    {
        return std::isfinite(point.x) && std::isfinite(point.y) && std::isfinite(point.z) &&
            bot.GetMap()->isInLineOfSight(eye.x, eye.y, eye.z, point.x, point.y, point.z,
                bot.GetPhaseMask(), VMAP::ModelIgnoreFlags::Nothing);
    };
    if (object->GetGOInfo()->type == GAMEOBJECT_TYPE_QUESTGIVER && std::isfinite(scale) &&
        bounds->minX < bounds->maxX && bounds->minY < bounds->maxY)
    {
        // A tall questgiver can obscure its own centre and top. Use the same
        // oriented display bounds as native interaction, without the range padding.
        G3D::Vector3 const localEye = rotation.transpose() * (eye - origin);
        G3D::Vector3 const face{
            std::clamp(localEye.x, bounds->minX * scale, bounds->maxX * scale),
            std::clamp(localEye.y, bounds->minY * scale, bounds->maxY * scale),
            std::clamp(localEye.z, bounds->minZ * scale, bounds->maxZ * scale)};
        if ((localEye - face).squaredLength() > 0.0001f && visible(origin + rotation * face))
            return nullptr;
    }
    G3D::Vector3 const upperCentre{
        (bounds->minX + bounds->maxX) * scale * 0.5f,
        (bounds->minY + bounds->maxY) * scale * 0.5f, bounds->maxZ * scale + 0.05f};
    return visible(origin + rotation * upperCentre) ? nullptr : "object-line-of-sight-blocked";
}

QuestObjectUseResult TryUseQuestObject(Player& bot, GameObject& object, QuestPlanData const& data)
{
    if (bot.GetQuestStatus(data.questId) != QUEST_STATUS_INCOMPLETE)
        return {"object-objective-inactive"};
    QuestObjectiveData const* objective = nullptr;
    for (QuestObjectiveData const& candidate : data.objectives)
        if (candidate.kind == QuestObjectiveKind::GameObject && candidate.entry == object.GetEntry() &&
            bot.GetQuestObjectiveCounter(candidate.id) < candidate.amount)
        {
            objective = &candidate;
            break;
        }
    if (!objective)
        return {"object-objective-inactive"};
    uint32 const before = bot.GetQuestObjectiveCounter(objective->id);
    if (!bot.GetSession() || !bot.IsAlive() || bot.GetGroup() || bot.IsInCombat() || bot.IsMounted() ||
        bot.HasUnitState(UNIT_STATE_ROOT | UNIT_STATE_STUNNED | UNIT_STATE_LOST_CONTROL) || bot.IsNonMeleeSpellCasted(false))
        return {"object-interaction-blocked", true};
    GameObjectTemplate const* info = object.GetGOInfo();
    if (!info || object.GetEntry() != objective->entry || object.GetOwnerGUID() || object.GetScriptId() || !object.AI() ||
        !IsSupportedQuestObject(*info, data.questId))
        return {"object-unsupported"};
    if (object.HasFlag(GAMEOBJECT_FIELD_FLAGS, GO_FLAG_LOCKED | GO_FLAG_INTERACT_COND | GO_FLAG_NOT_SELECTABLE))
        return {"object-not-ready"};
    if (object.getLootState() != GO_READY || object.GetGoState() != GO_STATE_READY ||
        object.HasFlag(GAMEOBJECT_FIELD_FLAGS, GO_FLAG_IN_USE))
        return {"object-not-ready", true};
    if (char const* reason = QuestObjectApproachRejection(bot, &object))
        return {reason};

    WorldPackets::GameObject::GameObjUse request(WorldPacket(CMSG_GAMEOBJ_USE, 0));
    request.Guid = object.GetGUID();
    bot.GetSession()->HandleGameObjectUseOpcode(request);
    return {bot.GetQuestObjectiveCounter(objective->id) > before ? "used" : "object-no-quest-progress"};
}
}
