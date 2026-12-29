/*
 * Copyright (C) 2016+ AzerothCore <www.azerothcore.org>, released under GNU GPL v2 license, you may redistribute it
 * and/or modify it under version 2 of the License, or (at your option), any later version.
 */

#include "ActionExecutionTrace.h"
#include "MovementActions.h"

#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <optional>
#include <string>
#include <algorithm>

#include "Event.h"
#include "PositionValue.h"
#include "G3D/Vector3.h"
#include "GameObject.h"
#include "LastMovementValue.h"
#include "Log.h"
#include "Map.h"
#include "MotionMaster.h"
#include "MoveSpline.h"
#include "MoveSplineInitArgs.h"
#include "MovementGenerator.h"
#include "ObjectDefines.h"
#include "ObjectGuid.h"
#include "PathGenerator.h"
#include "PlayerbotAI.h"
#include "PlayerbotAIConfig.h"
#include "Playerbots.h"
#include "PlayerbotSpec.h"
#include "Position.h"

#include "AreaTrigger.h"
#include "CellImpl.h"
#include "Corpse.h"
#include "DynamicObject.h"
#include "GridNotifiers.h"
#include "GridNotifiersImpl.h"
#include "GridObject.h"

#include "Random.h"
#include "ServerFacade.h"
#include "SharedDefines.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"

#include "Timer.h"
#include "Transport.h"
#include "Unit.h"
#include "Vehicle.h"
#include "WaypointMovementGenerator.h"

namespace
{
bool IsNavigationEndpointReached(G3D::Vector3 const& actual, G3D::Vector3 const& expected)
{
    G3D::Vector3 const delta = actual - expected;
    return delta.x * delta.x + delta.y * delta.y < 1.0f && std::fabs(delta.z) < 1.0f;
}
}

MovementAction::MovementAction(PlayerbotAI* botAI, std::string const name) : Action(botAI, name)
{
    bot = botAI->GetBot();
}

void MovementAction::ClearIdleState()
{
    context->GetValue<time_t>("stay time")->Set(0);
    context->GetValue<PositionMap&>("position")->Get()["random"].Reset();
}

void MovementAction::WaitForReach(float distance)
{
    float delay = 1000.0f * MoveDelay(distance);

    if (delay > sPlayerbotAIConfig->maxWaitForMove)
        delay = sPlayerbotAIConfig->maxWaitForMove;

    Unit* target = *botAI->GetAiObjectContext()->GetValue<Unit*>("current target");
    Unit* player = *botAI->GetAiObjectContext()->GetValue<Unit*>("enemy player target");
    if ((player || target) && delay > sPlayerbotAIConfig->globalCoolDown)
        delay = sPlayerbotAIConfig->globalCoolDown;

    if (delay < 0)
        delay = 0;

    botAI->SetNextCheckDelay((uint32)delay);
}

void MovementAction::UpdateMovementState()
{
    auto botInLiquidState = bot->GetLiquidStatus();

    if ((botInLiquidState & LIQUID_MAP_IN_WATER) || (botInLiquidState & LIQUID_MAP_UNDER_WATER))
    {
        bot->SetSwim(true);
    }
    else
    {
        bot->SetSwim(false);
    }

    bool onGround = bot->GetPositionZ() < bot->GetMapWaterOrGroundLevel(bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ()) + 1.0f;

    // Keep bot->SendMovementFlagUpdate() withing the if statements to not intefere with bot behavior on ground/(shallow) waters
    if (!bot->HasUnitMovementFlag(MOVEMENTFLAG_FLYING) &&
        bot->HasAuraType(SPELL_AURA_MOD_INCREASE_MOUNTED_FLIGHT_SPEED) && !onGround)
    {
        bot->AddUnitMovementFlag(MOVEMENTFLAG_FLYING);
        bot->SendMovementFlagUpdate();
    }

    else if (bot->HasUnitMovementFlag(MOVEMENTFLAG_FLYING) &&
        (!bot->HasAuraType(SPELL_AURA_MOD_INCREASE_MOUNTED_FLIGHT_SPEED) || onGround))
    {
        bot->RemoveUnitMovementFlag(MOVEMENTFLAG_FLYING);
        bot->SendMovementFlagUpdate();
    }
}

bool MovementAction::ChaseTo(WorldObject* obj, float distance, float angle)
{
    if (!IsMovingAllowed())
    {
        return false;
    }

    if (Vehicle* vehicle = bot->GetVehicle())
    {
        VehicleSeatEntry const* seat = vehicle->GetSeatForPassenger(bot);
        if (!seat || !seat->CanControl())
            return false;

        // vehicle->GetMotionMaster()->Clear();
        vehicle->GetBase()->GetMotionMaster()->MoveChase((Unit*)obj, 30.0f);
        return true;
    }

    UpdateMovementState();

    if (!bot->IsStandState())
        bot->SetStandState(UNIT_STAND_STATE_STAND);

    if (bot->IsNonMeleeSpellCasted(true))
    {
        bot->CastStop();
        botAI->InterruptSpell();
    }

    bot->GetMotionMaster()->MoveChase((Unit*)obj, distance);

    // TODO shouldnt this use "last movement" value?
    WaitForReach(bot->GetExactDist2d(obj) - distance);
    return true;
}

bool MovementAction::ReachCombatTo(Unit* target, float distance)
{
    ActionExecutionTrace::Target(target);
    if (!IsMovingAllowed(target))
        return ActionExecutionTrace::Fail("reach/movement-not-allowed");

    float const requestedDistance = distance;
    float tx = target->GetPositionX();
    float ty = target->GetPositionY();
    float tz = target->GetPositionZ();
    float combatDistance = bot->GetCombatReach() + target->GetCombatReach();
    distance += combatDistance;

    bool const melee = requestedDistance <= sPlayerbotAIConfig->meleeDistance + 0.1f;
    Position reposition = bot->GetPosition();
    bool const needsReposition = melee && target->GetMeleeRepositionPoint(bot, reposition);
    if (bot->GetExactDist(tx, ty, tz) <= distance && !needsReposition && bot->IsWithinLOSInMap(target))
        return ActionExecutionTrace::Fail("reach/already-in-range");

    float const disToGo = bot->GetExactDist(tx, ty, tz) - distance;
    bool contactPoint = false;
    if (needsReposition)
    {
        reposition.GetPosition(tx, ty, tz);
        contactPoint = true;
    }
    else if (melee && disToGo < 10.0f)
    {
        // Reserve stable angles around a shared target so Playerbots do not
        // all shorten their paths to the same contact point.
        uint32 lane = (bot->GetGUID().GetCounter() * 2654435761U
            ^ target->GetGUID().GetCounter() * 2246822519U) % 16U;
        float angle = float(2.0 * M_PI) * float(lane) / 16.0f;
        target->GetNearPoint(bot, tx, ty, tz, CONTACT_DISTANCE, angle);
        Position point(tx, ty, tz);
        target->GetMeleeRepositionPoint(bot, point);
        point.GetPosition(tx, ty, tz);
        contactPoint = true;
    }

    G3D::Vector3 const targetPosition(target->GetPositionX(), target->GetPositionY(), target->GetPositionZ());
    auto canReachTargetFrom = [&](G3D::Vector3 const& point, float range)
    {
        return (point - targetPosition).length() <= range &&
            bot->GetMap()->isInLineOfSight(point.x, point.y, point.z + bot->GetCollisionHeight(),
                targetPosition.x, targetPosition.y, targetPosition.z + target->GetCollisionHeight(),
                bot->GetPhaseMask(), VMAP::ModelIgnoreFlags::Nothing);
    };
    // A reserved angle separates attackers on flat ground, but terrain can
    // put its contact point outside combat range or behind an obstacle. Do
    // not keep approaching that same unusable point on every AI update.
    if (contactPoint && !canReachTargetFrom({tx, ty, tz}, distance))
    {
        target->GetPosition(tx, ty, tz);
        contactPoint = false;
    }

    // Combat must use the same checked ground/water corridors as objective
    // movement. The legacy preliminary path could select a river-bottom point
    // before MoveTo ever reached that planner, leaving the bot unable to chase.
    bool usingNavigation = true;
    Movement::PointsArray path = SearchForBestPath(tx, ty, tz, usingNavigation, true);
    if (contactPoint && (path.size() < 2 || !canReachTargetFrom(path.back(), distance)))
    {
        // Projection can also collapse the preferred point onto our current
        // position, or leave its actual endpoint out of range. Try the target
        // corridor once, then shorten it below; never force a direct segment.
        contactPoint = false;
        path = SearchForBestPath(targetPosition.x, targetPosition.y, targetPosition.z, usingNavigation, true);
    }
    if (path.size() < 2)
        return ActionExecutionTrace::Fail("reach/no-path");
    float shortenTo = distance;

    // Avoid walking too far when moving towards each other
    if (!contactPoint && disToGo >= 10.0f)
        shortenTo = disToGo / 2 + distance;

    G3D::Vector3 endPos = path.back();
    if (!contactPoint)
    {
        for (size_t i = 1; i < path.size(); ++i)
        {
            G3D::Vector3 const& point = path[i];
            // Stop at a reachable path vertex with sight of the opponent.
            // Range alone can leave a caster firing into a wall indefinitely.
            if (canReachTargetFrom(point, shortenTo))
            {
                endPos = point;
                break;
            }
        }
    }
    return MoveTo(target->GetMapId(), endPos.x, endPos.y, endPos.z, false, false, false, false,
        MovementPriority::MOVEMENT_COMBAT, true);
}

bool MovementAction::IsDuplicateMove(uint32 mapId, float x, float y, float z)
{
    LastMovement& lastMove = *context->GetValue<LastMovement&>("last movement");

    // heuristic 5s
    if (lastMove.msTime + sPlayerbotAIConfig->maxWaitForMove < getMSTime() ||
        lastMove.lastMoveShort.GetExactDist(x, y, z) > 0.01f)
        return false;

    return true;
}

bool MovementAction::IsWaitingForLastMove(MovementPriority priority)
{
    LastMovement& lastMove = *context->GetValue<LastMovement&>("last movement");

    if (priority > lastMove.priority)
        return false;

    // heuristic 5s
    if (lastMove.lastdelayTime + lastMove.msTime > getMSTime())
        return true;

    return false;
}

float MovementAction::MoveDelay(float distance, bool backwards)
{
    float speed;
    if (bot->isSwimming())
    {
        speed = backwards ? bot->GetSpeed(MOVE_SWIM_BACK) : bot->GetSpeed(MOVE_SWIM);
    }
    else if (bot->IsFlying())
    {
        speed = backwards ? bot->GetSpeed(MOVE_FLIGHT_BACK) : bot->GetSpeed(MOVE_FLIGHT);
    }
    else
    {
        speed = backwards ? bot->GetSpeed(MOVE_RUN_BACK) : bot->GetSpeed(MOVE_RUN);
    }
    float delay = distance / speed;
    return delay;
}

bool MovementAction::MoveTo(WorldObject* target, float distance, MovementPriority priority)
{
    if (!IsMovingAllowed(target))
        return false;

    float bx = bot->GetPositionX();
    float by = bot->GetPositionY();
    float bz = bot->GetPositionZ();

    float tz = target->GetPositionZ();

    float distanceToTarget = bot->GetDistance(target);
    float angle = bot->GetAngle(target);
    float needToGo = distanceToTarget - distance;

    float maxDistance = sPlayerbotAIConfig->spellDistance;
    if (needToGo > 0 && needToGo > maxDistance)
        needToGo = maxDistance;
    else if (needToGo < 0 && needToGo < -maxDistance)
        needToGo = -maxDistance;

    float dx = cos(angle) * needToGo + bx;
    float dy = sin(angle) * needToGo + by;
    float dz;  // = std::max(bz, tz); // calc accurate z position to avoid stuck
    if (distanceToTarget > CONTACT_DISTANCE)
    {
        dz = bz + (tz - bz) * (needToGo / distanceToTarget);
    }
    else
    {
        dz = tz;
    }
    return MoveTo(target->GetMapId(), dx, dy, dz, false, false, false, false, priority);
}

bool MovementAction::MoveTo(uint32 mapId, float x, float y, float z, bool idle, bool react, bool normal_only,
    bool exact_waypoint, MovementPriority priority, bool lessDelay, bool backwards)
{
    lastMoveFailure = MoveFailure::None;
    UpdateMovementState();
    // Never turn an invalid destination into an unchecked fallback movement.
    if (mapId != bot->GetMapId() || !Trinity::IsValidMapCoord(x, y, z))
    {
        LogNavigationResult("rejected", "invalid-map-or-coordinates", 0, 0, x, y, z, true);
        return ActionExecutionTrace::Fail("move/invalid-coordinates");
    }
    if (!IsMovingAllowed(mapId, x, y, z))
    {
        return ActionExecutionTrace::Fail("move/not-allowed");
    }
    if (!bot->GetVehicle() && !bot->GetTransport() && !bot->IsFlying() && !CanStartGroundMovement(x, y, z))
    {
        lastMoveFailure = MoveFailure::RecoveryExhausted;
        return ActionExecutionTrace::Fail("move/recovery-exhausted");
    }
    if (IsDuplicateMove(mapId, x, y, z))
    {
        return ActionExecutionTrace::Fail("move/duplicate");
    }
    if (IsWaitingForLastMove(priority))
    {
        return ActionExecutionTrace::Fail("move/waiting-for-last-move");
    }
    bool const battlegroundGroundMovement = bot->InBattleground();
    if (battlegroundGroundMovement)
        normal_only = true;
    bool const sourceInWater = bot->IsUnderWater() || bot->IsInWater();
    bool const destinationInWater = bot->GetMap()->GetLiquidStatus(bot->GetPhaseMask(), x, y, z,
        MAP_ALL_LIQUIDS, nullptr, bot->GetCollisionHeight()) & MAP_LIQUID_STATUS_IN_CONTACT;
    // Underwater movement to another underwater point is genuinely 3D. When
    // the destination is on land, use the mixed ground/water navmesh instead
    // of drawing one long spline through the river bank or terrain.
    bool generatePath = normal_only || battlegroundGroundMovement
        || (!bot->IsFlying() && (!sourceInWater || !destinationInWater));
    if (Vehicle* vehicle = bot->GetVehicle())
    {
        VehicleSeatEntry const* seat = vehicle->GetSeatForPassenger(bot);
        Unit* vehicleBase = vehicle->GetBase();
        if (!vehicleBase || !seat || !seat->CanControl())  // is passenger and cant move anyway
            return ActionExecutionTrace::Fail("move/vehicle-no-control");
        generatePath = !vehicleBase->CanFly();

        float distance = vehicleBase->GetExactDist(x, y, z);  // use vehicle distance, not bot
        if (distance > 0.01f)
        {
            MotionMaster& mm = *vehicleBase->GetMotionMaster();  // need to move vehicle, not bot
            AI_VALUE(LastMovement&, "last movement").groundMovement.owner.reset();
            mm.Clear();
            if (!backwards)
            {
                mm.MovePoint(0, x, y, z, generatePath);
            }
            else
            {
                mm.MovePointBackwards(0, x, y, z, generatePath);
            }
            float speed = backwards ? vehicleBase->GetSpeed(MOVE_RUN_BACK) : vehicleBase->GetSpeed(MOVE_RUN);
            float delay = 1000.0f * (distance / speed);
            if (lessDelay)
            {
                delay -= botAI->GetReactDelay();
            }
            delay = std::max(.0f, delay);
            delay = std::min((float)sPlayerbotAIConfig->maxWaitForMove, delay);
            AI_VALUE(LastMovement&, "last movement").Set(mapId, x, y, z, bot->GetOrientation(), delay, priority);
            return true;
        }
    }
    else if (!generatePath || bot->GetTransport())
    {
        float distance = bot->GetExactDist(x, y, z);
        if (distance > 0.01f)
        {
            if (bot->IsSitState())
                bot->SetStandState(UNIT_STAND_STATE_STAND);

            MotionMaster& mm = *bot->GetMotionMaster();
            AI_VALUE(LastMovement&, "last movement").groundMovement.owner.reset();
            mm.Clear();
            if (!backwards)
            {
                mm.MovePoint(0, x, y, z, generatePath);
            }
            else
            {
                mm.MovePointBackwards(0, x, y, z, generatePath);
            }
            float delay = 1000.0f * MoveDelay(distance, backwards);
            if (lessDelay)
            {
                delay -= botAI->GetReactDelay();
            }
            delay = std::max(.0f, delay);
            delay = std::min((float)sPlayerbotAIConfig->maxWaitForMove, delay);
            AI_VALUE(LastMovement&, "last movement").Set(mapId, x, y, z, bot->GetOrientation(), delay, priority);
            return true;
        }
    }
    else
    {
        Movement::PointsArray path = SearchForBestPath(x, y, z, generatePath, normal_only);
        if (path.size() < 2)
        {
            lastMoveFailure = MoveFailure::Route;
            return ActionExecutionTrace::Fail("move/no-path");
        }
        // Partial paths may stop before the requested destination. Move to
        // the reachable endpoint and keep the movement bookkeeping in sync.
        G3D::Vector3 const& endP = path.back();
        float distance = bot->GetExactDist(endP.x, endP.y, endP.z);
        if (distance > 0.01f)
        {
            if (bot->IsSitState())
                bot->SetStandState(UNIT_STAND_STATE_STAND);

            MotionMaster& mm = *bot->GetMotionMaster();
            mm.Clear();
            if (generatePath)
            {
                if (!mm.MovePointPath(0, path))
                    return ActionExecutionTrace::Fail("move/dispatch-failed");
            }
            else if (!backwards)
            {
                mm.MovePoint(0, endP.x, endP.y, endP.z, generatePath);
            }
            else
            {
                mm.MovePointBackwards(0, endP.x, endP.y, endP.z, generatePath);
            }
            float routeDistance = 0.0f;
            for (size_t i = 1; i < path.size(); ++i)
            {
                G3D::Vector3 const delta = path[i] - path[i - 1];
                routeDistance += delta.length();
            }
            float delay = 1000.0f * MoveDelay(routeDistance, backwards);
            if (lessDelay)
            {
                delay -= botAI->GetReactDelay();
            }
            delay = std::max(.0f, delay);
            delay = std::min((float)sPlayerbotAIConfig->maxWaitForMove, delay);
            AI_VALUE(LastMovement&, "last movement").Set(mapId, endP.x, endP.y, endP.z, bot->GetOrientation(), delay, priority);
            TrackGroundMovement(x, y, z, normal_only, backwards);
            return true;
        }
    }
    return ActionExecutionTrace::Fail("move/no-distance");
}

bool MoveRandomAction::Execute(Event event)
{
    float distance = sPlayerbotAIConfig->tooCloseDistance + urand(10, 30);
    const float x = bot->GetPositionX();
    const float y = bot->GetPositionY();
    const float z = bot->GetPositionZ();
    int attempts = 5;
    uint32 moveAttempts = 0;
    bool const diagnose = ActionExecutionTrace::Enabled();
    Map* map = bot->GetMap();
    while (--attempts)
    {
        float angle = (float)rand_norm() * 2 * static_cast<float>(M_PI);
        float dx = x + distance * cos(angle);
        float dy = y + distance * sin(angle);
        float dz = z;
        G3D::Vector3 const requested(dx, dy, dz);
        auto logCandidate = [&](char const* outcome)
        {
            if (diagnose)
                TC_LOG_DEBUG("playerbots.execution", "event=move-random-candidate bot={} map={} instance={} attempt={} outcome={} from=({},{},{}) requested=({},{},{}) adjusted=({},{},{}) phase={} inWater={} underWater={} bodyHeight={}",
                    bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(), 5 - attempts, outcome,
                    x, y, z, requested.x, requested.y, requested.z, dx, dy, dz, bot->GetPhaseMask(),
                    bot->IsInWater(), bot->IsUnderWater(), bot->GetCollisionHeight());
        };
        if (!map->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(),
            dx, dy, dz))
        {
            logCandidate("coordinates-rejected");
            continue;
        }

        if (map->IsInWater(bot->GetPhaseMask(), dx, dy, dz))
        {
            logCandidate("water-rejected");
            continue;
        }

        ++moveAttempts;
        logCandidate("move-to");
        bool moved = MoveTo(bot->GetMapId(), dx, dy, dz, false, false, false, true);
        if (moved)
            return true;
    }

    // Preserve the last MoveTo cause when the planner was actually called.
    if (!moveAttempts)
        return ActionExecutionTrace::Fail("move-random/no-candidate");
    return false;
}

bool MovementAction::MoveNear(uint32 mapId, float x, float y, float z, float distance, MovementPriority priority)
{
    float angle = GetFollowAngle();
    return MoveTo(mapId, x + cos(angle) * distance, y + sin(angle) * distance, z, false, false, false, false, priority);
}

bool MovementAction::MoveNear(WorldObject* target, float distance, MovementPriority priority)
{
    if (!target)
        return false;

    distance += target->GetCombatReach();

    float followAngle = GetFollowAngle();

    for (float angle = followAngle; angle <= followAngle + static_cast<float>(2 * M_PI);
        angle += static_cast<float>(M_PI / 4.f))
    {
        float x = target->GetPositionX() + cos(angle) * distance;
        float y = target->GetPositionY() + sin(angle) * distance;
        float z = target->GetPositionZ();

        if (!bot->IsWithinLOS(x, y, z))
            continue;

        bool moved = MoveTo(target->GetMapId(), x, y, z, false, false, false, false, priority);
        if (moved)
            return true;
    }

    // botAI->TellError("All paths not in LOS");
    return false;
}

float MovementAction::GetFollowAngle()
{
    Player* master = GetMaster();
    Group* group = master ? master->GetGroup() : bot->GetGroup();
    if (!group)
        return 0.0f;

    uint32 index = 1;
    for (GroupReference* ref = group->GetFirstMember(); ref; ref = ref->next())
    {
        if (ref->GetSource() == master)
            continue;

        if (ref->GetSource() == bot)
            return 2 * M_PI / (group->GetMembersCount() - 1) * index;

        ++index;
    }

    return 0;
}

bool MoveRandomAction::isUseful()
{
    return true;
}

bool MovementAction::IsMovingAllowed(WorldObject* target)
{
    if (!target)
        return ActionExecutionTrace::Fail("move/no-target");

    if (bot->GetMapId() != target->GetMapId())
        return ActionExecutionTrace::Fail("move/target-map-mismatch");

    return IsMovingAllowed();
}

bool MovementAction::IsMovingAllowed(uint32 mapId, float x, float y, float z)
{
    return IsMovingAllowed();
}

bool MovementAction::IsMovingAllowed()
{
    // do not allow if not vehicle driver
    if (botAI->IsInVehicle() && !botAI->IsInVehicle(true))
        return ActionExecutionTrace::Fail("move/vehicle-passenger");

    if (bot->isFrozen() || bot->IsPolymorphed() || (bot->isDead() && !bot->HasPlayerFlag(PLAYER_FLAGS_GHOST)) ||
        bot->IsBeingTeleported() || bot->HasRootAura() || bot->HasSpiritOfRedemptionAura() ||
        bot->HasConfuseAura() || bot->IsCharmed() || bot->HasStunAura() ||
        bot->IsInFlight() || bot->HasUnitState(UNIT_STATE_LOST_CONTROL))
        return ActionExecutionTrace::Fail("move/state-blocked");

    if (bot->GetMotionMaster()->GetMotionSlotType(MOTION_SLOT_CONTROLLED) != NULL_MOTION_TYPE)
    {
        return ActionExecutionTrace::Fail("move/controlled-motion");
    }

    return bot->GetMotionMaster()->GetCurrentMovementGeneratorType() != FLIGHT_MOTION_TYPE;
}

bool MoveRandomAction::isPossible()
{
    if (bot->IsInCombat() ||
        !AI_VALUE(bool, "can move around") ||
        !bot->CanFreeMove() ||
        !botAI->CanMove()) return false;

    return true;
}

bool MovementAction::Follow(Unit* target, float distance) { return Follow(target, distance, GetFollowAngle()); }
bool MovementAction::Follow(Unit* target, float distance, float angle)
{
    UpdateMovementState();

    if (!target)
        return false;

    if (!bot->InBattleground() && sServerFacade->IsDistanceLessOrEqualThan(sServerFacade->GetDistance2d(bot, target),
        sPlayerbotAIConfig->followDistance))
    {
        // botAI->TellError("No need to follow");
        return false;
    }

    // Move to target corpse if alive.
    if (!target->IsAlive() && bot->IsAlive() && target->GetGUID().IsPlayer())
    {
        Player* pTarget = (Player*)target;

        Corpse* corpse = pTarget->GetCorpse();

        if (corpse)
        {
            WorldPosition botPos(bot);
            WorldPosition cPos(corpse);

            if (botPos.fDist(cPos) > sPlayerbotAIConfig->spellDistance)
                return MoveTo(cPos.getMapId(), cPos.getX(), cPos.getY(), cPos.getZ());
        }
    }

    if (sServerFacade->IsDistanceGreaterOrEqualThan(sServerFacade->GetDistance2d(bot, target),
        sPlayerbotAIConfig->sightDistance))
    {
        if (target->GetGUID().IsPlayer())
        {
            Player* pTarget = (Player*)target;

            PlayerbotAI* targetBotAI = GET_PLAYERBOT_AI(pTarget);
            if (targetBotAI)  // Try to move to where the bot is going if it is closer and in the same direction.
            {
                WorldPosition botPos(bot);
                WorldPosition tarPos(target);
                WorldPosition longMove =
                    targetBotAI->GetAiObjectContext()->GetValue<WorldPosition>("last long move")->Get();

                if (longMove)
                {
                    float lDist = botPos.fDist(longMove);
                    float tDist = botPos.fDist(tarPos);
                    float ang = botPos.getAngleBetween(tarPos, longMove);
                    if ((lDist * 1.5 < tDist && ang < static_cast<float>(M_PI) / 2) ||
                        target->HasUnitState(UNIT_STATE_IN_FLIGHT))
                    {
                        return MoveTo(longMove.getMapId(), longMove.getX(), longMove.getY(), longMove.getZ());
                    }
                }
            }
            else
            {
                if (pTarget->HasUnitState(UNIT_STATE_IN_FLIGHT))  // Move to where the player is flying to.
                {
                    TaxiPathNodeList const& tMap = static_cast<FlightPathMovementGenerator*>(pTarget->GetMotionMaster()->top())->GetPath();
                    if (!tMap.empty())
                    {
                        /*const TaxiPathNodeEntry& tEnd = tMap[tMap.GetTotalLength()];
                        return MoveTo(tEnd.MapId, tEnd.LocX, tEnd.LocY, tEnd.LocZ);*/
                    }
                }
            }
        }

        if (!target->HasUnitState(UNIT_STATE_IN_FLIGHT))
            return MoveTo(target, sPlayerbotAIConfig->followDistance);
    }

    if (sServerFacade->IsDistanceLessOrEqualThan(sServerFacade->GetDistance2d(bot, target),
        sPlayerbotAIConfig->followDistance))
    {
        // botAI->TellError("No need to follow");
        return false;
    }

    if (target->IsFriendlyTo(bot) && bot->IsMounted() && AI_VALUE(GuidVector, "all targets").empty())
        distance += angle;

    if (!bot->InBattleground() && sServerFacade->IsDistanceLessOrEqualThan(sServerFacade->GetDistance2d(bot, target),
        sPlayerbotAIConfig->followDistance))
    {
        // botAI->TellError("No need to follow");
        return false;
    }

    bot->HandleEmoteCommand(0);

    if (bot->IsSitState())
        bot->SetStandState(UNIT_STAND_STATE_STAND);

    if (bot->IsNonMeleeSpellCasted(true))
    {
        bot->CastStop();
        botAI->InterruptSpell();
    }

    // AI_VALUE(LastMovement&, "last movement").Set(target);
    ClearIdleState();

    if (bot->GetMotionMaster()->GetCurrentMovementGeneratorType() == FOLLOW_MOTION_TYPE)
    {
        Unit* currentTarget = sServerFacade->GetChaseTarget(bot);
        if (currentTarget && currentTarget->GetGUID() == target->GetGUID())
            return false;
    }

    if (bot->GetMotionMaster()->GetCurrentMovementGeneratorType() != FOLLOW_MOTION_TYPE)
        bot->GetMotionMaster()->Clear();

    bot->GetMotionMaster()->MoveFollow(target, distance, angle);
    return true;
}

void MovementAction::LogNavigationResult(char const* outcome, char const* reason, uint32 type, uint32 attempts,
    float x, float y, float z, bool warning, NavigationDiagnostics const* diagnostics)
{
    LastMovement& last = AI_VALUE(LastMovement&, "last movement");
    uint32 const now = getMSTime();
    if (last.navigationLogStarted && (!warning || last.navigationLogWarning) &&
        getMSTimeDiff(last.navigationLogTime, now) < sPlayerbotAIConfig->navigationLogInterval)
    {
        ++last.navigationLogSuppressed;
        return;
    }
    uint32 const suppressed = last.navigationLogSuppressed;
    last.navigationLogStarted = true;
    last.navigationLogWarning = warning;
    last.navigationLogTime = now;
    last.navigationLogSuppressed = 0;
    NavigationDiagnostics const empty;
    NavigationDiagnostics const& d = diagnostics ? *diagnostics : empty;
    if (warning && d.mismatchAttempt)
    {
        // Only sample support after the shared throttle permits this warning.
        // Keep the first mismatch: a later alternative may fail at a waypoint
        // rather than at the bot's actual position.
        float const ground = bot->GetMapHeight(bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(), true, 50.0f);
        bool const groundValid = std::isfinite(ground) && ground > INVALID_HEIGHT;
        G3D::Vector3 const splineEnd = bot->movespline->FinalDestination();
        GroundMovementState const& tracked = last.groundMovement;
        // Snapshot applied effects, not just owned auras: hostile effects can
        // explain a displaced start. Cap the payload and report omissions.
        constexpr uint32 MaxLoggedAuras = 32;
        uint32 auraCount = 0;
        std::string auras;
        for (auto const& entry : bot->GetAppliedAuras())
        {
            AuraApplication const* application = entry.second;
            if (!application->GetEffectMask())
                continue;
            if (++auraCount > MaxLoggedAuras)
                continue;
            Aura const* aura = application->GetBase();
            if (!auras.empty())
                auras += ',';
            // spell ID : applied effect mask : remaining ms : caster GUID
            auras += std::to_string(aura->GetId()) + ':' + std::to_string(application->GetEffectMask())
                + ':' + std::to_string(aura->GetDuration()) + ':' + std::to_string(aura->GetCasterGUID().GetRawValue());
        }
        Unit const* victim = bot->GetVictim();
        // Keep the actual spline (including control points), not the rejected
        // candidate. One bounded record lets the stop monitor save it atomically.
        auto const& spline = bot->movespline->_Spline();
        auto const& controls = spline.getPoints();
        constexpr size_t MaxSplinePoints = 256;
        size_t const recorded = std::min(controls.size(), MaxSplinePoints);
        std::string splinePoints;
        for (size_t i = 0; i < recorded; ++i)
        {
            auto const& point = controls[i];
            if (i)
                splinePoints += ';';
            splinePoints += std::to_string(i) + ':' + std::to_string(point.x) + ','
                + std::to_string(point.y) + ',' + std::to_string(point.z);
        }
        int32 const first = spline.first(), lastPoint = spline.last();
        int32 const current = bot->movespline->_currentSplineIdx();
        // Chords are the real trajectory only for ordinary linear ground
        // splines in world coordinates. Never label an unsupported check clear.
        bool const checkSpline = bot->movespline->Initialized() && !bot->movespline->Finalized()
            && tracked.active && tracked.splineId == bot->movespline->GetId()
            && bot->GetMotionMaster()->GetCurrentMovementGeneratorType() == POINT_MOTION_TYPE
            && spline.mode() == Movement::SplineBase::ModeLinear && !spline.isCyclic()
            && !bot->movespline->onTransport && !bot->GetTransport() && !bot->GetVehicle()
            && !bot->IsFlying() && !bot->movespline->isFalling() && !bot->HasUnitState(UNIT_STATE_CHARGING)
            && controls.size() <= MaxSplinePoints && first >= 0 && lastPoint > first
            && size_t(lastPoint) < controls.size() && current >= first && current < lastPoint;
        std::string splineLos;
        int32 currentLinkLos = -1;
        float const bodyHeight = bot->GetCollisionHeight() * 0.5f;
        auto clear = [&](G3D::Vector3 const& a, G3D::Vector3 const& b)
        {
            return bot->GetMap()->isInLineOfSight(a.x, a.y, a.z + bodyHeight,
                b.x, b.y, b.z + bodyHeight, bot->GetPhaseMask(), VMAP::ModelIgnoreFlags::Nothing);
        };
        if (checkSpline)
        {
            for (int32 i = first; i < lastPoint; ++i)
            {
                if (i != first)
                    splineLos += ';';
                splineLos += std::to_string(i) + ':' + (clear(controls[i], controls[i + 1]) ? "1" : "0");
            }
            currentLinkLos = clear(G3D::Vector3(bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ()), controls[current + 1]);
        }
        TC_LOG_WARN("playerbots.navigation", "action='{}' bot={} map={} instance={} outcome=start-mismatch-state attempt={} stage={} queryFrom=({},{},{}) pathStart=({},{},{}) startOffset={} botGroundZ={} groundValid={} groundDelta={} movementFlags={} falling={} charging={} stopped={} motionType={} controlledMotionType={} spline={} splineFinalized={} splineFalling={} splineEnd=({},{},{}) tracked={} trackedActive={} trackedSpline={} combat={} victim={} rooted={} stunned={} lostControl={} splineMode={} splineCyclic={} splineTransport={} splineFirst={} splineLast={} splineCurrent={} splinePointCount={} splinePointsOmitted={} splinePoints='{}' splineLosChecked={} splineBodyHeight={} splinePhase={} splineLos='{}' currentLinkLos={} auraCount={} aurasOmitted={} auras='{}'",
            getName(), bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(),
            d.mismatchAttempt, d.mismatchStage, d.mismatchFrom.x, d.mismatchFrom.y, d.mismatchFrom.z,
            d.mismatchStart.x, d.mismatchStart.y, d.mismatchStart.z, (d.mismatchStart - d.mismatchFrom).length(),
            ground, groundValid, groundValid ? bot->GetPositionZ() - ground : 0.0f,
            bot->GetUnitMovementFlags(), bot->IsFalling(), bot->HasUnitState(UNIT_STATE_CHARGING), bot->IsStopped(),
            uint32(bot->GetMotionMaster()->GetCurrentMovementGeneratorType()),
            uint32(bot->GetMotionMaster()->GetMotionSlotType(MOTION_SLOT_CONTROLLED)),
            bot->movespline->GetId(), bot->movespline->Finalized(), bot->movespline->isFalling(),
            splineEnd.x, splineEnd.y, splineEnd.z, tracked.tracked, tracked.active, tracked.splineId,
            bot->IsInCombat(), victim ? victim->GetGUID().GetRawValue() : 0,
            bot->HasUnitState(UNIT_STATE_ROOT), bot->HasUnitState(UNIT_STATE_STUNNED),
            bot->HasUnitState(UNIT_STATE_LOST_CONTROL), uint32(spline.mode()), spline.isCyclic(), bot->movespline->onTransport,
            first, lastPoint, current, controls.size(), controls.size() - recorded, splinePoints,
            checkSpline, bodyHeight, bot->GetPhaseMask(), splineLos, currentLinkLos, auraCount,
            auraCount > MaxLoggedAuras ? auraCount - MaxLoggedAuras : 0, auras);
    }
    if (warning)
        TC_LOG_WARN("playerbots.navigation", "action='{}' bot={} map={} instance={} from=({},{},{}) target=({},{},{}) outcome={} reason={} pathType={} attempts={} primaryReason={} primaryType={} lastStage={} lastReason={} lastType={} queryFrom=({},{},{}) queryTo=({},{},{}) endOffset={} blockedAttempt={} blockedStage={} blockedFrom=({},{},{}) blockedTo=({},{},{}) bodyHeight={} inWater={} underWater={} swimming={} suppressed={}",
            getName(), bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(), bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(),
            x, y, z, outcome, reason, type, attempts, d.primaryReason, d.primaryType, d.stage, d.lastReason, d.lastType,
            d.queryFrom.x, d.queryFrom.y, d.queryFrom.z, d.queryTo.x, d.queryTo.y, d.queryTo.z, d.endOffset,
            d.blockedAttempt, d.blockedStage, d.blockedFrom.x, d.blockedFrom.y, d.blockedFrom.z,
            d.blockedTo.x, d.blockedTo.y, d.blockedTo.z, bot->GetCollisionHeight() * 0.5f, bot->IsInWater(), bot->IsUnderWater(),
            bot->HasUnitMovementFlag(MOVEMENTFLAG_SWIMMING), suppressed);
    else
        TC_LOG_INFO("playerbots.navigation", "action='{}' bot={} map={} instance={} from=({},{},{}) target=({},{},{}) outcome={} reason={} pathType={} attempts={} primaryReason={} primaryType={} lastStage={} lastReason={} lastType={} queryFrom=({},{},{}) queryTo=({},{},{}) endOffset={} blockedAttempt={} blockedStage={} blockedFrom=({},{},{}) blockedTo=({},{},{}) bodyHeight={} inWater={} underWater={} swimming={} suppressed={}",
            getName(), bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(), bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(),
            x, y, z, outcome, reason, type, attempts, d.primaryReason, d.primaryType, d.stage, d.lastReason, d.lastType,
            d.queryFrom.x, d.queryFrom.y, d.queryFrom.z, d.queryTo.x, d.queryTo.y, d.queryTo.z, d.endOffset,
            d.blockedAttempt, d.blockedStage, d.blockedFrom.x, d.blockedFrom.y, d.blockedFrom.z,
            d.blockedTo.x, d.blockedTo.y, d.blockedTo.z, bot->GetCollisionHeight() * 0.5f, bot->IsInWater(), bot->IsUnderWater(),
            bot->HasUnitMovementFlag(MOVEMENTFLAG_SWIMMING), suppressed);
}

bool MovementAction::CanStartGroundMovement(float x, float y, float z)
{
    GroundMovementState& state = AI_VALUE(LastMovement&, "last movement").groundMovement;
    if (!state.exhausted || !state.Matches(bot->GetMapId(), bot->GetInstanceId(), {x, y, z}))
        return true;
    G3D::Vector3 const position(bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ());
    if ((position - state.anchor).length() > 2.0f)
    {
        state = {};
        return true;
    }
    return false;
}

void MovementAction::TrackGroundMovement(float x, float y, float z, bool normalOnly, bool backwards)
{
    GroundMovementState& state = AI_VALUE(LastMovement&, "last movement").groundMovement;
    bool const continuing = state.Matches(bot->GetMapId(), bot->GetInstanceId(), {x, y, z});
    if (!continuing)
        state = {};
    state.owner.reset();
    if (!state.active)
    {
        state.anchor = {bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ()};
        state.idleMs = 0;
    }
    state.tracked = state.active = true;
    state.mapId = bot->GetMapId();
    state.instanceId = bot->GetInstanceId();
    state.goal = {x, y, z};
    state.normalOnly = normalOnly;
    state.backwards = backwards;
    state.generator = bot->GetMotionMaster()->top();
    state.splineId = bot->movespline->GetId();
    state.endpoint = bot->movespline->FinalDestination();
    // Correlate issued motion with path-query diagnostics without changing
    // movement or flooding INFO/WARN with every successful primary route.
    TC_LOG_DEBUG("playerbots.navigation", "bot={} map={} instance={} outcome=ground-movement-started spline={} from=({},{},{}) goal=({},{},{}) endpoint=({},{},{}) normalOnly={} backwards={}",
        bot->GetGUID().GetCounter(), state.mapId, state.instanceId, state.splineId,
        bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(),
        state.goal.x, state.goal.y, state.goal.z, state.endpoint.x, state.endpoint.y, state.endpoint.z,
        normalOnly, backwards);
}

void MovementAction::LogStuckResult(char const* outcome, uint32 attempts, bool warning)
{
    GroundMovementState const& state = AI_VALUE(LastMovement&, "last movement").groundMovement;
    // Events are bounded by timeout/attempt budget, independent of path-log throttling.
    if (warning)
        TC_LOG_WARN("playerbots.navigation", "bot={} map={} instance={} outcome={} recoveryAttempt={}/{} idleMs={} from=({},{},{}) goal=({},{},{}) endpoint=({},{},{}) spline={}",
            bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(), outcome, attempts, sPlayerbotAIConfig->stuckMaxAttempts, state.idleMs,
            bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(), state.goal.x, state.goal.y, state.goal.z,
            state.endpoint.x, state.endpoint.y, state.endpoint.z, state.splineId);
    else
        TC_LOG_INFO("playerbots.navigation", "bot={} map={} instance={} outcome={} recoveryAttempt={} from=({},{},{}) goal=({},{},{})",
            bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(), outcome, attempts,
            bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(), state.goal.x, state.goal.y, state.goal.z);
}

void MovementAction::CheckStuck(uint32 elapsed)
{
    LastMovement& last = AI_VALUE(LastMovement&, "last movement");
    GroundMovementState& state = last.groundMovement;
    MotionMaster& mm = *bot->GetMotionMaster();
    bool const swimming = bot->IsInWater() || bot->IsUnderWater();
    // Native chase and idle bots need the same water mode refresh as issued
    // point routes. A transition must not wait for another AI MoveTo call.
    if (!bot->GetVehicle() && !bot->GetTransport() && !bot->IsFlying()
        && !bot->IsBeingTeleported() && bot->IsAlive() && bot->SetSwim(swimming))
        mm.PropagateSpeedChange();
    if (!state.active)
        return;
    if (state.mapId != bot->GetMapId() || state.instanceId != bot->GetInstanceId() ||
        bot->GetVehicle() || bot->GetTransport() || bot->IsFlying() ||
        bot->IsBeingTeleported() || !bot->IsAlive() || mm.top() != state.generator ||
        mm.GetCurrentMovementGeneratorType() != POINT_MOTION_TYPE)
    {
        state = {};
        return;
    }
    G3D::Vector3 const position(bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ());
    float const speed = bot->GetSpeed(swimming ? (state.backwards ? MOVE_SWIM_BACK : MOVE_SWIM)
        : (state.backwards ? MOVE_RUN_BACK : MOVE_RUN));
    if (!IsMovingAllowed() || bot->HasUnitState(UNIT_STATE_ROOT | UNIT_STATE_STUNNED) ||
        bot->IsNonMeleeSpellCasted(false) || bot->IsSitState() || speed <= 0.01f)
    {
        state.anchor = position;
        state.idleMs = 0;
        return;
    }
    if (IsNavigationEndpointReached(position, state.goal))
    {
        if (state.attempts)
            LogStuckResult("stuck-goal-reached", state.attempts, false);
        state = {};
        return;
    }
    if (state.recovering && (position - state.recoveryStart).length() >= 2.0f)
    {
        LogStuckResult("stuck-progress-restored", state.attempts, false);
        state.recovering = false;
    }
    // Intentional StopMoving and a completed partial route are not a stuck bot.
    if (bot->movespline->Finalized() || bot->IsStopped())
    {
        state.active = false;
        state.idleMs = 0;
        return;
    }
    // Same generator can relaunch its spline after a speed change.
    if (state.splineId != bot->movespline->GetId())
    {
        if ((state.endpoint - bot->movespline->FinalDestination()).length() > 0.1f)
        {
            state = {};
            return;
        }
        state.splineId = bot->movespline->GetId();
    }
    float const threshold = std::clamp(speed * 0.5f, 0.05f, 0.5f);
    if ((position - state.anchor).length() >= threshold)
    {
        state.anchor = position;
        state.idleMs = 0;
        return;
    }
    // Do not interpret a long server stall as seconds of observed immobility.
    state.idleMs += std::min<uint32>(elapsed, 1000);
    if (state.idleMs < sPlayerbotAIConfig->stuckTimeout)
        return;
    LogStuckResult("stuck-detected", state.attempts);
    // Recovery includes waiting after a failed route query, not only a newly
    // launched spline. Callers may observe this without running another watchdog.
    if (!state.recovering)
    {
        state.recovering = true;
        state.recoveryStart = position;
    }
    auto exhaust = [&]()
    {
        LogStuckResult("stuck-recovery-exhausted", state.attempts);
        bot->StopMoving();
        mm.MovementExpired(); // Only the tracked top; preserve underlying motion.
        state.active = state.recovering = false;
        state.exhausted = true;
        state.anchor = position;
        last.lastdelayTime = 0;
    };
    if (state.attempts >= sPlayerbotAIConfig->stuckMaxAttempts)
    {
        exhaust();
        return;
    }
    ++state.attempts;
    state.idleMs = 0;
    bool navigation = true;
    // The primary/direct route has already failed at runtime. Require a new
    // navigated waypoint route, never force that same straight line again.
    Movement::PointsArray path = SearchForBestPath(state.goal.x, state.goal.y, state.goal.z, navigation, true, state.attempts);
    if (path.size() < 2 || !navigation)
    {
        LogStuckResult("stuck-recovery-no-route", state.attempts);
        if (state.attempts >= sPlayerbotAIConfig->stuckMaxAttempts)
            exhaust();
        return;
    }
    // MovePointPath replaces its active slot itself; clearing the whole stack
    // here would discard unrelated lower-priority movement.
    if (!mm.MovePointPath(0, path))
    {
        exhaust();
        return;
    }
    state.generator = mm.top();
    state.splineId = bot->movespline->GetId();
    state.endpoint = path.back();
    state.anchor = state.recoveryStart = position;
    state.recovering = true;
    last.Set(state.mapId, path.back().x, path.back().y, path.back().z, bot->GetOrientation(), 0, last.priority);
    LogStuckResult("stuck-recovery-started", state.attempts, false);
}

bool MovementAction::ValidateWaterConnection(G3D::Vector3 const& from, G3D::Vector3 const& to)
{
    float distance = (to - from).length();
    if (distance > 16.0f)
        return false;
    uint32 steps = std::max<uint32>(1, uint32(std::ceil(distance / 0.5f)));
    for (uint32 step = 0; step <= steps; ++step)
    {
        G3D::Vector3 point = from + (to - from) * (float(step) / float(steps));
        LiquidData liquid{};
        if (bot->GetMap()->GetLiquidStatus(bot->GetPhaseMask(), point.x, point.y, point.z,
            MAP_ALL_LIQUIDS, &liquid, bot->GetCollisionHeight()) == LIQUID_MAP_NO_WATER ||
            !std::isfinite(liquid.level) || liquid.level <= INVALID_HEIGHT ||
            liquid.level <= liquid.depth_level || point.z < liquid.depth_level - 0.05f ||
            point.z > liquid.level + 0.75f)
            return false;
    }
    // The voxel water surface may lie slightly above the liquid plane. Every
    // intermediate sample must still be over water and above its bottom, and
    // the swim segment must not pass through a bank, wall or underwater roof.
    float eye = bot->GetCollisionHeight() * 0.5f;
    return bot->GetMap()->isInLineOfSight(from.x, from.y, from.z + eye,
        to.x, to.y, to.z + eye, bot->GetPhaseMask(), VMAP::ModelIgnoreFlags::Nothing);
}

bool MovementAction::ValidateGroundConnection(G3D::Vector3 const& from, G3D::Vector3 const& to)
{
    // Detour's voxel surface and the exact terrain surface can differ near
    // polygon edges. Connect only a short, supported, unobstructed segment.
    // This must not accept a shortcut over a cliff, hole, roof or dry bank.
    float distance = (to - from).length();
    if (distance > 3.0f)
        return false;
    float eye = bot->GetCollisionHeight() * 0.5f;
    if (!bot->GetMap()->isInLineOfSight(from.x, from.y, from.z + eye,
        to.x, to.y, to.z + eye, bot->GetPhaseMask(), VMAP::ModelIgnoreFlags::Nothing))
        return false;
    uint32 steps = std::max<uint32>(1, uint32(std::ceil(distance / 0.25f)));
    for (uint32 step = 0; step <= steps; ++step)
    {
        G3D::Vector3 point = from + (to - from) * (float(step) / float(steps));
        LiquidData liquid{};
        if (bot->GetMap()->GetLiquidStatus(bot->GetPhaseMask(), point.x, point.y, point.z,
            MAP_ALL_LIQUIDS, &liquid, bot->GetCollisionHeight()) != LIQUID_MAP_NO_WATER
            && std::isfinite(liquid.level) && liquid.level > liquid.depth_level
            && point.z >= liquid.depth_level - 0.05f && point.z <= liquid.level + 0.75f)
            continue; // A short shore transition may become supported by water.
        // GetMapHeight already raises the ray origin by Z_OFFSET_FIND_HEIGHT.
        // Raising it twice can put a supporting VMAP surface beyond the 4 m
        // search and select the terrain underneath a bridge instead.
        float ground = bot->GetMapHeight(point.x, point.y, point.z, true, 4.0f);
        if (!std::isfinite(ground) || ground <= INVALID_HEIGHT
            || std::fabs(point.z - ground) > 2.0f)
            return false;
    }
    return true;
}

struct MovementAction::NavigationPathSearch
{
    MovementAction& owner;
    Player* bot;
    float x;
    float y;
    float z;
    bool& usingNavigation;
    bool normalOnly;
    uint32 recoveryAttempt;
    G3D::Vector3 start;
    G3D::Vector3 destination;
    NavigationDetourState* detour;
    float distance = 0.0f;
    uint32 limit = 1;
    uint32 attempts = 0;
    uint32 lastType = PATHFIND_BLANK;
    char const* reason = "no-path";
    NavigationDiagnostics diagnostics;
    bool unavailable = false;
    bool startBridge = false;
    bool avoidLiquids = false;
    bool hasObstruction = false;
    G3D::Vector3 obstruction;
    uint32 now = 0;
    bool aroundObstruction = false;
    G3D::Vector3 origin;
    Movement::PointsArray bypass;
    float bypassRemaining = 0.0f;

    NavigationPathSearch(MovementAction& action, float px, float py, float pz, bool& navigation,
        bool onlyNormal, uint32 recovery, G3D::Vector3 const* startPosition, NavigationDetourState& detourState)
        : owner(action), bot(action.bot), x(px), y(py), z(pz), usingNavigation(navigation),
          normalOnly(onlyNormal), recoveryAttempt(recovery),
          start(startPosition ? *startPosition
              : G3D::Vector3(action.bot->GetPositionX(), action.bot->GetPositionY(), action.bot->GetPositionZ())),
          destination(px, py, pz), detour(&detourState)
    {
    }

    static void RetainReplanOverlap(Movement::PointsArray& points)
    {
        // Restart before, rather than exactly on, a point-buffer boundary.
        // Nearest-poly selection at the last smoothed point can choose an
        // adjacent isolated layer even though the original corridor crossed
        // it. Keeping a short validated overlap lets the next spline carry the
        // bot through that boundary before another independent query starts.
        constexpr float ReplanOverlap = 8.0f;
        if (points.size() <= 2)
            return;
        float overlap = 0.0f;
        size_t end = points.size() - 1;
        while (end > 1 && overlap < ReplanOverlap)
        {
            overlap += (points[end] - points[end - 1]).length();
            --end;
        }
        points.resize(end + 1);
    }

    void RememberContinuation(Movement::PointsArray const& points)
    {
        detour->continuation.assign(points.begin(), points.end());
        detour->updatedAt = now;
    }

    void LogResult(char const* outcome, char const* resultReason, uint32 type, bool warning)
    {
        diagnostics.lastReason = reason;
        diagnostics.lastType = lastType;
        owner.LogNavigationResult(outcome, resultReason, type, attempts, x, y, z, warning, &diagnostics);
    }

    void RecordObstruction(char const* stage, Movement::PointsArray const& points)
    {
        if (std::string(reason) == "path-body-obstructed" && points.size() >= 2)
        {
            // NormalizePath truncates at the first blocked segment. Copy its
            // evidence before later queries replace the path and failure reason.
            diagnostics.blockedAttempt = attempts;
            diagnostics.blockedStage = stage;
            diagnostics.blockedFrom = points[points.size() - 2];
            diagnostics.blockedTo = points.back();
        }
        if (std::string(reason) == "path-body-obstructed" && !points.empty())
        {
            obstruction = points.back();
            hasObstruction = true;
            // A water corridor can approach a bridge/bank from below even
            // though a land corridor is connected. Retry with land preference.
            if (bot->IsInWater() || bot->IsUnderWater())
                avoidLiquids = true;
        }
        if (std::string(reason) == "invalid-ground-height" && points.size() >= 2)
        {
            // NormalizePath retains the first unsupported point at the end.
            // Centre the existing bounded search on its supported predecessor,
            // not the distant source or the underground height. Every bypass
            // leg must still pass the complete native path validation.
            obstruction = points[points.size() - 2];
            hasObstruction = true;
        }
    }

    void RecordStartBridge(G3D::Vector3 const& from, PathType type, Movement::PointsArray const& points)
    {
        startBridge = false;
        if (!points.empty() && ((type & PATHFIND_FARFROMPOLY_START) || (points.front() - from).length() > 1.0f))
            startBridge = owner.ValidateWaterConnection(from, points.front());
    }

    void LogQuery(G3D::Vector3 const& from, G3D::Vector3 const& to, bool calculated, PathType type,
        PathGenerator& gen, Movement::PointsArray const& points, uint32 queryStart)
    {
        TC_LOG_DEBUG("playerbots.navigation", "bot={} map={} instance={} attempt={}/{} from=({},{},{}) to=({},{},{}) calculated={} pathType={} queryStatus={} queryNodes={} reason={} points={} startOffset={} endOffset={} progress={} queryMs={}",
            bot->GetGUID().GetCounter(), bot->GetMapId(), bot->GetInstanceId(), attempts, limit,
            from.x, from.y, from.z, to.x, to.y, to.z, calculated, uint32(type), gen.GetPathQueryStatus(), gen.GetPathQueryNodeLimit(), reason, points.size(),
            points.empty() ? -1.0f : (points.front() - from).length(),
            points.empty() ? -1.0f : (points.back() - to).length(),
            points.empty() ? -1.0f : (points.back() - from).length(), getMSTimeDiff(queryStart, getMSTime()));
    }

    bool QueryPath(G3D::Vector3 const& from, G3D::Vector3 const& to, char const* stage,
        PathType& type, Movement::PointsArray& points)
    {
        diagnostics.stage = stage;
        diagnostics.queryFrom = from;
        diagnostics.queryTo = to;
        // Private bounded query: never resize/mutate the shared NPC query.
        PathGenerator gen(bot, 4096);
        // A deeply submerged start still needs a corridor to the shore.
        // Connect to its water polygon with a checked swimming segment below,
        // instead of letting the core replace the whole route with a shortcut.
        gen.SetUseWaterShortcut(false);
        gen.SetTravelSpeeds(bot->GetSpeed(MOVE_RUN), avoidLiquids ? 0.01f : bot->GetSpeed(MOVE_SWIM));
        uint32 const queryStart = getMSTime();
        bool const calculated = gen.CalculatePath(to.x, to.y, to.z, false, false, false, &from);
        type = gen.GetPathType();
        lastType = type;
        reason = gen.GetPathFailureReason();
        if (std::string(reason) == "unsafe-surface-normalization" || std::string(reason) == "smoothing-loop")
            avoidLiquids = true;
        // No amount of waypoint searching can repair a missing map or query.
        unavailable = !gen.HasNavigationData() || (type & PATHFIND_NOT_USING_PATH);
        points = gen.GetPath();
        diagnostics.endOffset = points.empty() ? -1.0f : (points.back() - to).length();
        RecordObstruction(stage, points);
        RecordStartBridge(from, type, points);
        LogQuery(from, to, calculated, type, gen, points, queryStart);
        return calculated && (type & (PATHFIND_NORMAL | PATHFIND_INCOMPLETE | PATHFIND_SHORT))
            && !(type & (PATHFIND_NOPATH | PATHFIND_SHORTCUT | PATHFIND_NOT_USING_PATH))
            && (!(type & PATHFIND_FARFROMPOLY_START) || startBridge);
    }

    bool ValidateQueryPoints(G3D::Vector3 const& from, G3D::Vector3 const& to, bool completeOnly,
        char const* stage, PathType type, Movement::PointsArray& points)
    {
        if (points.size() < 2 || std::any_of(points.begin(), points.end(), [](G3D::Vector3 const& point)
            { return !Trinity::IsValidMapCoord(point.x, point.y, point.z); }))
        {
            reason = "invalid-or-empty-path";
            return false;
        }
        if ((points.front() - from).length() > 0.1f && !startBridge)
        {
            if (!owner.ValidateGroundConnection(from, points.front()))
            {
                if (!diagnostics.mismatchAttempt)
                {
                    diagnostics.mismatchAttempt = attempts;
                    diagnostics.mismatchStage = stage;
                    diagnostics.mismatchFrom = from;
                    diagnostics.mismatchStart = points.front();
                }
                reason = "path-start-mismatch";
                return false;
            }
            points.insert(points.begin(), from);
        }
        if ((points.front() - from).length() > 0.1f && startBridge)
            points.insert(points.begin(), from);
        if ((points.back() - from).length() <= 0.01f)
        {
            reason = "path-no-progress";
            return false;
        }
        bool const bridgedComplete = startBridge && !(type & PATHFIND_FARFROMPOLY_END)
            && IsNavigationEndpointReached(points.back(), to);
        if (completeOnly && (((type & PATHFIND_INCOMPLETE) && !bridgedComplete)
            || (type & (PATHFIND_SHORT | PATHFIND_FARFROMPOLY_END)) ||
            !IsNavigationEndpointReached(points.back(), to)))
        {
            if (std::string(reason) == "none")
                reason = "destination-not-reached";
            return false;
        }
        return true;
    }

    Movement::PointsArray Query(G3D::Vector3 const& from, G3D::Vector3 const& to, bool completeOnly,
        char const* stage)
    {
        if (attempts >= limit)
            return {};
        ++attempts;
        PathType type = PATHFIND_BLANK;
        Movement::PointsArray points;
        if (!QueryPath(from, to, stage, type, points))
            return {};
        if (!ValidateQueryPoints(from, to, completeOnly, stage, type, points))
            return {};
        return points;
    }

    std::optional<Movement::PointsArray> TryContinuationCandidate(Movement::PointsArray& retreat,
        char const* primaryReason, uint32 primaryType)
    {
        Movement::PointsArray continuation = Query(retreat.back(), destination, false, "continuation");
        if (continuation.empty())
            return std::nullopt;
        bool const continuationComplete = !(lastType & (PATHFIND_SHORT | PATHFIND_FARFROMPOLY_END))
            && (!(lastType & PATHFIND_INCOMPLETE) || startBridge)
            && IsNavigationEndpointReached(continuation.back(), destination);
        if (!continuationComplete && !(lastType & PATHFIND_SHORT))
        {
            if (std::string(reason) == "none")
                reason = "continuation-destination-not-reached";
            return std::nullopt;
        }
        if ((retreat.back() - continuation.front()).length() > 0.1f)
        {
            reason = "discontinuous-continuation";
            return std::nullopt;
        }
        retreat.insert(retreat.end(), continuation.begin() + 1, continuation.end());
        bool const partialContinuation = !continuationComplete;
        bool const truncated = retreat.size() > MAX_POINT_PATH_LENGTH;
        if (truncated)
            retreat.resize(MAX_POINT_PATH_LENGTH);
        if (truncated || partialContinuation)
            RetainReplanOverlap(retreat);
        if (truncated || partialContinuation)
            RememberContinuation(retreat);
        else
            detour->continuation.clear();
        LogResult(partialContinuation ? "partial-continuation-retreat-route"
            : "continuation-retreat-route", primaryReason, primaryType, false);
        return retreat;
    }

    std::optional<Movement::PointsArray> TryContinuationRetreat(Movement::PointsArray const& partial,
        char const* primaryReason, uint32 primaryType)
    {
        // A validated partial spline can finish beside an overlapping or isolated
        // navmesh layer. If the next query cannot safely connect its actual start
        // to Detour's projected start, walk backwards over the remembered spline
        // and retry from an earlier point. This is not a direct fallback: every
        // retreat segment came from the preceding validated route and is checked
        // again, while every forward continuation is a normal bounded mmap query.
        if (recoveryAttempt || !partial.empty() || std::string(primaryReason) != "path-start-mismatch"
            || detour->continuation.size() < 2 || (detour->continuation.back() - start).length() > 1.5f)
            return std::nullopt;

        Movement::PointsArray retreat{start};
        float retreatDistance = 0.0f;
        for (size_t index = detour->continuation.size() - 1; index > 0 && attempts < limit; --index)
        {
            G3D::Vector3 const& candidate = detour->continuation[index - 1];
            float const step = (retreat.back() - candidate).length();
            if (step <= 0.01f)
                continue;
            if (!owner.ValidateGroundConnection(retreat.back(), candidate))
                break;
            retreat.push_back(candidate);
            retreatDistance += step;
            if (retreatDistance < 4.0f)
                continue;
            if (auto continuation = TryContinuationCandidate(retreat, primaryReason, primaryType))
                return continuation;
        }
        return std::nullopt;
    }

    std::optional<G3D::Vector3> BuildAlternativeWaypoint(uint32 candidate, float horizontal, float dx, float dy)
    {
        // Planning can fail before a movement generator is launched, so
        // the running-spline recovery counter cannot advance this search.
        // Rotate bounded lateral candidates across those failed calls too.
        uint32 const variant = recoveryAttempt ? candidate + recoveryAttempt * limit
            : (candidate + detour->nextVariant) % 32;
        uint32 const lateralVariant = recoveryAttempt ? variant : variant % 16;
        float forward = aroundObstruction ? -2.0f : std::min(horizontal * 0.5f, 16.0f);
        float side = (lateralVariant % 2 ? -1.0f : 1.0f) * (8.0f + 8.0f * (lateralVariant / 2));
        if (aroundObstruction && !recoveryAttempt)
        {
            // A shallow pool or concave bank can require leaving in the
            // opposite direction first. Lateral-only candidates cannot
            // find that exit, regardless of how far sideways they search.
            static constexpr float forwardFactors[] = {0, 0, -0.707107f, -0.707107f, 0.707107f, 0.707107f, -1, 1};
            static constexpr float sideFactors[] = {1, -1, 0.707107f, -0.707107f, 0.707107f, -0.707107f, 0, 0};
            // Try both sides at increasing radii before changing direction.
            // Spending every query on the 8 m ring repeatedly crosses long
            // fences, even when a wider two-leg corridor is unobstructed.
            uint32 const direction = (variant / 8) * 2 + variant % 2;
            float const radius = 8.0f * float(1u << ((variant % 8) / 2));
            forward += forwardFactors[direction] * radius;
            side = sideFactors[direction] * radius;
        }
        float const wx = origin.x + (dx * forward - dy * side) / horizontal;
        float const wy = origin.y + (dy * forward + dx * side) / horizontal;
        // GetMapHeight already raises the ray by Z_OFFSET_FIND_HEIGHT.
        // Raising the short obstruction probe again can miss a VMAP floor
        // and choose unreachable terrain underneath it (e.g. Townhall).
        float wz = bot->GetMapHeight(wx, wy, origin.z + (aroundObstruction ? 0.0f : 8.0f),
            true, aroundObstruction ? 4.0f : 50.0f);
        if (bot->CanSwim())
        {
            LiquidData liquid{};
            if (bot->GetMap()->GetLiquidStatus(bot->GetPhaseMask(), wx, wy, wz,
                MAP_ALL_LIQUIDS, &liquid, bot->GetCollisionHeight()) != LIQUID_MAP_NO_WATER
                && std::isfinite(liquid.level) && liquid.level > liquid.depth_level)
            {
                // Detour's liquid corridor is at the water plane. Asking
                // for the river bottom marks a valid bypass FARFROMPOLY_END.
                // The path normalizer supplies the swimmer's feet height.
                wz = std::max(wz, liquid.level);
            }
        }
        if (wz == INVALID_HEIGHT || !Trinity::IsValidMapCoord(wx, wy, wz) || std::fabs(wz - origin.z) > 8.0f)
            return std::nullopt;
        return G3D::Vector3(wx, wy, wz);
    }

    std::optional<Movement::PointsArray> TryAlternativeCandidate(G3D::Vector3 const& waypoint,
        char const* primaryReason, uint32 primaryType)
    {
        Movement::PointsArray first = Query(start, waypoint, false, "alternative-first");
        if (first.empty())
            return std::nullopt;
        if (aroundObstruction && (lastType & PATHFIND_SHORT))
        {
            // A long, collision-free leg toward the bypass may itself
            // fill the point buffer. Replan from its validated endpoint.
            RetainReplanOverlap(first);
            RememberContinuation(first);
            LogResult("partial-alternative-route", reason, lastType, false);
            return first;
        }
        // A waypoint selected from ground height can be below the water
        // surface corridor. Accept that vertical adjustment only inside
        // a continuous, unobstructed liquid volume at the same XY.
        bool const reachedWaypoint = IsNavigationEndpointReached(first.back(), waypoint)
            || (std::hypot(first.back().x - waypoint.x, first.back().y - waypoint.y) <= 1.0f
                && owner.ValidateWaterConnection(waypoint, first.back()));
        if ((lastType & (PATHFIND_INCOMPLETE | PATHFIND_SHORT | PATHFIND_FARFROMPOLY_END))
            || !reachedWaypoint)
        {
            if (std::string(reason) == "none")
                reason = "waypoint-not-reached";
            return std::nullopt;
        }
        // Several separate obstacles may lie on the remaining corridor.
        // Retain a fully validated bypass leg while looking for a complete
        // alternative. It must end clear of the original obstruction and
        // away from recent origins. A bounded retreat is necessary when
        // the first part of a real obstacle bypass leads away from the goal.
        float const remaining = (first.back() - destination).length();
        if (aroundObstruction && remaining < bypassRemaining && detour->origins.size() < 16
            && (first.back() - origin).length() >= 4.0f && (first.back() - start).length() >= 4.0f
            && std::none_of(detour->origins.begin(), detour->origins.end(), [&](G3D::Vector3 const& previous)
                { return (first.back() - previous).length() < 4.0f; }))
        {
            bypass = first;
            bypassRemaining = remaining;
        }
        // A complete alternative needs a second query. If failed first
        // legs used the budget unevenly, do not discard the final allowed
        // first-leg query; a validated obstruction bypass can still move.
        if (attempts >= limit)
        {
            reason = "query-budget-exhausted";
            return std::nullopt;
        }
        return TryAlternativeSecondLeg(first, primaryReason, primaryType);
    }

    std::optional<Movement::PointsArray> TryAlternativeSecondLeg(Movement::PointsArray& first,
        char const* primaryReason, uint32 primaryType)
    {
        // Use the first route's actual endpoint, not a theoretical waypoint.
        Movement::PointsArray second = Query(first.back(), destination, false, "alternative-second");
        if (second.empty())
            return std::nullopt;
        bool const secondComplete = !(lastType & (PATHFIND_SHORT | PATHFIND_FARFROMPOLY_END))
            && (!(lastType & PATHFIND_INCOMPLETE) || startBridge)
            && IsNavigationEndpointReached(second.back(), destination);
        // Only an explicitly bounded, validated prefix is a usable
        // truncated second leg; a mesh-hole corridor is not a detour.
        if (!secondComplete && !(lastType & PATHFIND_SHORT))
        {
            if (std::string(reason) == "none")
                reason = "alternative-destination-not-reached";
            return std::nullopt;
        }
        if ((first.back() - second.front()).length() > 0.1f)
        {
            reason = "discontinuous-alternative";
            return std::nullopt;
        }
        first.insert(first.end(), second.begin() + 1, second.end());
        bool const partialSecond = !secondComplete;
        if (first.size() > MAX_POINT_PATH_LENGTH || partialSecond)
        {
            // Both legs are validated. Execute their bounded prefix and
            // replan from its endpoint, as for a normal partial corridor.
            // Never replace the omitted tail with a straight segment.
            if (first.size() > MAX_POINT_PATH_LENGTH)
                first.resize(MAX_POINT_PATH_LENGTH);
            RetainReplanOverlap(first);
            RememberContinuation(first);
            LogResult("partial-alternative-route", partialSecond ? reason : "path-point-limit", primaryType, false);
            return first;
        }
        detour->continuation.clear();
        LogResult("alternative-route", primaryReason, primaryType, false);
        return first;
    }

    std::optional<Movement::PointsArray> TryAlternativeRoutes(char const* primaryReason, uint32 primaryType)
    {
        // Detour already searches connected polygons. These are distinct two-leg
        // searches, useful for local mesh/smoothing failures or query-node limits,
        // not repeated calls with identical start/end coordinates.
        // A blocked segment can be far ahead of the starting point. Place the
        // alternatives beside that obstruction, not beside the already safe start.
        aroundObstruction = hasObstruction;
        origin = aroundObstruction ? obstruction : start;
        bypass.clear();
        bypassRemaining = distance + 16.0f;
        float dx = x - origin.x;
        float dy = y - origin.y;
        float horizontal = std::sqrt(dx * dx + dy * dy);
        if (aroundObstruction && horizontal <= 0.1f)
        {
            // The last blocked segment may end at the destination itself. Keep
            // the detour centred on the obstacle, using the approach direction
            // when obstacle-to-goal cannot define a stable horizontal direction.
            dx = x - start.x;
            dy = y - start.y;
            horizontal = std::sqrt(dx * dx + dy * dy);
        }
        if (unavailable || horizontal <= 0.1f || bot->GetTransport())
            return std::nullopt;
        // Height-invalid candidates do not spend a path query. Inspect at most
        // the finite obstruction ring, while keeping the expensive query budget.
        uint32 const candidateLimit = aroundObstruction && !recoveryAttempt ? 32 : limit;
        for (uint32 candidate = 0; candidate < candidateLimit && attempts < limit; ++candidate)
        {
            std::optional<G3D::Vector3> waypoint = BuildAlternativeWaypoint(candidate, horizontal, dx, dy);
            if (!waypoint)
                continue;
            if (auto route = TryAlternativeCandidate(*waypoint, primaryReason, primaryType))
                return route;
        }
        return std::nullopt;
    }

    bool TryDirectFallback(Movement::PointsArray& result)
    {
        // A final no-navigation fallback remains available, but only as a short,
        // collision-checked step. Re-running normal route selection from the new
        // position is safer than a long spline that can cross terrain or geometry.
        G3D::Vector3 fallback = destination;
        constexpr float DirectFallbackStep = 8.0f;
        if (distance > DirectFallbackStep)
            fallback = start + (destination - start) * (DirectFallbackStep / distance);
        float fallbackX = fallback.x;
        float fallbackY = fallback.y;
        float fallbackZ = fallback.z;
        // The collision-only helper can accept a short segment that changes to an
        // overlapping navmesh layer through an unwalkable slope. Keep the native
        // collision checks and also require the core's ordinary climb validation.
        if (!bot->GetMap()->CanReachPositionAndGetValidCoords(bot, start.x, start.y, start.z,
            fallbackX, fallbackY, fallbackZ, true, true)
            || (G3D::Vector3(fallbackX, fallbackY, fallbackZ) - start).length() <= 0.01f)
            return false;
        result = {start, G3D::Vector3(fallbackX, fallbackY, fallbackZ)};
        return true;
    }

    Movement::PointsArray Finish(Movement::PointsArray const& partial, char const* primaryReason, uint32 primaryType)
    {
        if (!bypass.empty())
        {
            detour->origins.push_back(start);
            detour->updatedAt = now;
            detour->nextVariant = 0;
            RememberContinuation(bypass);
            LogResult("partial-alternative-route", "validated-obstacle-bypass", primaryType, false);
            return bypass;
        }
        detour->nextVariant = (detour->nextVariant + 2) % 32;
        detour->updatedAt = now;
        if (!recoveryAttempt && !partial.empty() && (partial.back() - destination).length() + 0.1f < distance)
        {
            RememberContinuation(partial);
            LogResult("partial-route", primaryReason, primaryType, true);
            return partial;
        }
        // Preserve callers' existing navigation-only safety contract (e.g. flee).
        if (normalOnly || bot->GetTransport())
        {
            LogResult("rejected", reason, lastType, true);
            return {};
        }
        usingNavigation = false;
        Movement::PointsArray fallback;
        if (!TryDirectFallback(fallback))
        {
            usingNavigation = true;
            LogResult("rejected", "unsafe-direct-fallback", primaryType, true);
            return {};
        }
        LogResult("fallback-direct", primaryReason, primaryType, true);
        return fallback;
    }

    Movement::PointsArray Run()
    {
        usingNavigation = true;
        if (!Trinity::IsValidMapCoord(start.x, start.y, start.z) || !Trinity::IsValidMapCoord(x, y, z))
        {
            owner.LogNavigationResult("rejected", "invalid-coordinates", 0, 0, x, y, z, true);
            return {};
        }
        distance = (destination - start).length();
        if (distance <= 0.01f)
        {
            // Empty here means there is no displacement, not a failed navmesh query.
            // Keep callers' existing failure result and expose this distinction.
            ActionExecutionTrace::Fail("path/no-distance");
            if (ActionExecutionTrace::Enabled())
                owner.LogNavigationResult("rejected", "no-distance", PATHFIND_BLANK, 0, x, y, z, false);
            return {};
        }

        // Nearby underwater gameplay is three-dimensional. A verified swim inside
        // the liquid volume need not climb to the surface just to reach its target.
        if (!recoveryAttempt && bot->IsUnderWater() && (bot->GetMap()->GetLiquidStatus(bot->GetPhaseMask(), x, y, z,
            MAP_ALL_LIQUIDS, nullptr, bot->GetCollisionHeight()) & LIQUID_MAP_UNDER_WATER)
            && owner.ValidateWaterConnection(start, destination))
            return {start, destination};

        limit = std::clamp<uint32>(sPlayerbotAIConfig->navigationMaxAttempts, 1, 10);
        now = getMSTime();
        if (detour->mapId != bot->GetMapId() || detour->instanceId != bot->GetInstanceId()
            || (detour->goal - destination).length() > 10.0f || getMSTimeDiff(detour->updatedAt, now) > 60000)
        {
            *detour = {};
            detour->mapId = bot->GetMapId();
            detour->instanceId = bot->GetInstanceId();
            detour->goal = destination;
        }

        Movement::PointsArray partial = Query(start, destination, false, "primary");
        diagnostics.primaryReason = !partial.empty() && !IsNavigationEndpointReached(partial.back(), destination)
            && std::string(reason) == "none" ? "destination-not-reached" : reason;
        diagnostics.primaryType = lastType;
        if (partial.empty() && avoidLiquids && attempts < limit)
            partial = Query(start, destination, false, "land-retry");
        uint32 const primaryType = lastType;
        bool const primaryStartBridge = startBridge;
        if (!partial.empty() && !IsNavigationEndpointReached(partial.back(), destination) && std::string(reason) == "none")
            reason = "destination-not-reached";
        char const* const primaryReason = reason;
        bool const primaryComplete = !partial.empty() && !(primaryType & (PATHFIND_SHORT | PATHFIND_FARFROMPOLY_END))
            && (!(primaryType & PATHFIND_INCOMPLETE) || primaryStartBridge)
            && IsNavigationEndpointReached(partial.back(), destination);
        if (!recoveryAttempt && primaryComplete)
        {
            detour->continuation.clear();
            return partial;
        }
        if (!recoveryAttempt && !partial.empty() && (primaryType & PATHFIND_SHORT))
        {
            RetainReplanOverlap(partial);
            RememberContinuation(partial);
            LogResult("partial-route", primaryReason, primaryType, false);
            return partial;
        }

        if (auto continuationRetreat = TryContinuationRetreat(partial, primaryReason, primaryType))
            return *continuationRetreat;
        if (auto alternativeRoute = TryAlternativeRoutes(primaryReason, primaryType))
            return *alternativeRoute;
        return Finish(partial, primaryReason, primaryType);
    }
};

Movement::PointsArray MovementAction::SearchForBestPath(float x, float y, float z, bool& usingNavigation, bool normalOnly, uint32 recoveryAttempt,
    G3D::Vector3 const* startPosition)
{
    NavigationDetourState& detour = AI_VALUE(LastMovement&, "last movement").navigationDetour;
    NavigationPathSearch search(*this, x, y, z, usingNavigation, normalOnly, recoveryAttempt, startPosition, detour);
    return search.Run();
}

namespace
{
Creature* FindNearestUntargetableHazard(Player* bot, float range)
{
    if (!bot || !bot->IsAlive() || !bot->IsInWorld())
        return nullptr;

    Creature* nearest = nullptr;
    for (Unit* attacker : bot->getAttackers())
    {
        if (!attacker || !attacker->IsAlive() || attacker->GetVictim() != bot)
            continue;

        Creature* creature = attacker->ToCreature();
        if (!creature || creature->IsControlledByPlayer() || !creature->HasUnitFlag(UNIT_FLAG_NOT_SELECTABLE))
            return nullptr;

        if (!nearest || bot->GetDistanceOrder(creature, nearest))
            nearest = creature;
    }

    // A pulsing hazard can keep the player in combat after its direct
    // attacker reference has expired or before it is added to getAttackers().
    std::list<Unit*> nearby;
    Trinity::AnyUnfriendlyUnitInObjectRangeCheck check(bot, bot, range);
    Trinity::UnitListSearcher<Trinity::AnyUnfriendlyUnitInObjectRangeCheck> searcher(bot, nearby, check);
    Cell::VisitAllObjects(bot, searcher, range);
    for (Unit* unit : nearby)
    {
        if (!unit || !unit->IsAlive() || !unit->IsInWorld() || unit->GetMapId() != bot->GetMapId() ||
            !unit->IsHostileTo(bot))
            continue;

        Creature* creature = unit->ToCreature();
        if (!creature || creature->IsControlledByPlayer() || !creature->HasUnitFlag(UNIT_FLAG_NOT_SELECTABLE))
            continue;

        if (!nearest || bot->GetDistanceOrder(creature, nearest))
            nearest = creature;
    }
    return nearest;
}
}

bool MovementAction::RetreatFromUntargetableAttackers()
{
    if (botAI->GetMaster() || bot->GetGroup() || bot->GetMap()->Instanceable() || bot->GetVictim() ||
        bot->GetVehicle() || bot->GetTransport() || bot->IsFlying())
    {
        botAI->SetUntargetableCombatHazard(false);
        return false;
    }

    Creature* nearest = FindNearestUntargetableHazard(bot, sPlayerbotAIConfig->sightDistance);
    if (!nearest)
    {
        botAI->SetUntargetableCombatHazard(false);
        return false;
    }

    botAI->SetUntargetableCombatHazard(true);
    if (bot->IsNonMeleeSpellCasted(false))
        bot->InterruptNonMeleeSpells(false);
    if (bot->isMoving() || !bot->movespline->Finalized())
        return true;

    // Keep issuing ground retreats until the hazard is out of sensory range
    // or the bounded combat timeout clears the lingering encounter.
    if (MoveAway(nearest, sPlayerbotAIConfig->sightDistance))
        TC_LOG_DEBUG("playerbots.execution", "event=retreat-untargetable bot={} attacker={} entry={}",
            bot->GetGUID().GetCounter(), nearest->GetGUID().GetCounter(), nearest->GetEntry());
    else
        TC_LOG_DEBUG("playerbots.execution", "event=retreat-untargetable-blocked bot={} attacker={} entry={}",
            bot->GetGUID().GetCounter(), nearest->GetGUID().GetCounter(), nearest->GetEntry());
    return true;
}

bool MovementAction::MoveAway(Unit* target, float distance, bool backwards)
{
    ActionExecutionTrace::Target(target);
    if (!target)
    {
        return ActionExecutionTrace::Fail("move-away/no-target");
    }
    float init_angle = target->GetAngle(bot);
    for (float delta = 0; delta <= M_PI / 2; delta += M_PI / 8)
    {
        float angle = init_angle + delta;
        float dx = bot->GetPositionX() + cos(angle) * distance;
        float dy = bot->GetPositionY() + sin(angle) * distance;
        float dz = bot->GetPositionZ();
        bool exact = true;
        if (!bot->GetMap()->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(),
            bot->GetPositionZ(), dx, dy, dz))
        {
            // disable prediction if position is invalid
            dx = bot->GetPositionX() + cos(angle) * distance;
            dy = bot->GetPositionY() + sin(angle) * distance;
            dz = bot->GetPositionZ();
            exact = false;
        }
        if (MoveTo(target->GetMapId(), dx, dy, dz, false, false, true, exact, MovementPriority::MOVEMENT_COMBAT, false, backwards))
        {
            return true;
        }
        if (delta == 0)
        {
            continue;
        }
        exact = true;
        angle = init_angle - delta;
        dx = bot->GetPositionX() + cos(angle) * distance;
        dy = bot->GetPositionY() + sin(angle) * distance;
        dz = bot->GetPositionZ();
        if (!bot->GetMap()->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(),
            bot->GetPositionZ(), dx, dy, dz))
        {
            // disable prediction if position is invalid
            dx = bot->GetPositionX() + cos(angle) * distance;
            dy = bot->GetPositionY() + sin(angle) * distance;
            dz = bot->GetPositionZ();
            exact = false;
        }
        if (MoveTo(target->GetMapId(), dx, dy, dz, false, false, true, exact, MovementPriority::MOVEMENT_COMBAT, false, backwards))
        {
            return true;
        }
    }
    return false;
}

bool MovementAction::Move(float angle, float distance)
{
    float x = bot->GetPositionX() + cos(angle) * distance;
    float y = bot->GetPositionY() + sin(angle) * distance;

    //TODO do we need GetMapWaterOrGroundLevel() if we're using CheckCollisionAndGetValidCoords() ?
    float z = bot->GetMapWaterOrGroundLevel(x, y, bot->GetPositionZ());
    if (z == -100000.0f || z == -200000.0f)
        z = bot->GetPositionZ();
    if (!bot->GetMap()->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(),
        bot->GetPositionZ(), x, y, z, false))
        return false;

    return MoveTo(bot->GetMapId(), x, y, z);
}

// just calculates average position of group and runs away from that position
bool MovementAction::MoveFromGroup(float distance)
{
    if (Group* group = bot->GetGroup())
    {
        uint32 mapId = bot->GetMapId();
        float closestDist = FLT_MAX;
        float x = 0.0f;
        float y = 0.0f;
        uint32 count = 0;

        for (GroupReference* gref = group->GetFirstMember(); gref; gref = gref->next())
        {
            Player* player = gref->GetSource();
            if (!player || player == bot || !player->IsAlive() || player->GetMapId() != mapId)
                continue;
            float dist = bot->GetDistance2d(player);
            if (closestDist > dist)
                closestDist = dist;
            x += player->GetPositionX();
            y += player->GetPositionY();
            count++;
        }

        if (count && closestDist < distance)
        {
            x /= count;
            y /= count;
            // x and y are now average position of the group members
            float angle = bot->GetAngle(x, y) + M_PI;
            return Move(angle, distance - closestDist);
        }
    }
    return false;
}

bool MovementAction::Flee(Unit* target)
{
    return true;
    //Player* master = GetMaster();
    //if (!target)
    //    target = master;

    //if (!target)
    //    return false;

    //if (!IsMovingAllowed())
    //{
    //    botAI->TellError("I am stuck while fleeing");
    //    return false;
    //}

    //bool foundFlee = false;
    //time_t lastFlee = AI_VALUE(LastMovement&, "last movement").lastFlee;
    //time_t now = time(0);
    //uint32 fleeDelay = urand(2, sPlayerbotAIConfig->returnDelay / 1000);

    //if (lastFlee)
    //{
    //    if ((now - lastFlee) <= fleeDelay)
    //    {
    //        return false;
    //    }
    //}

    //HostileReference* ref = target->GetThreatManager().getCurrentVictim();
    //if (ref && ref->getTarget() == bot)  // bot is target - try to flee to tank or master
    //{
    //    if (Group* group = bot->GetGroup())
    //    {
    //        Unit* fleeTarget = nullptr;
    //        float fleeDistance = sPlayerbotAIConfig->sightDistance;

    //        for (GroupReference* gref = group->GetFirstMember(); gref; gref = gref->next())
    //        {
    //            Player* player = gref->GetSource();
    //            if (!player || player == bot || !player->IsAlive())
    //                continue;

    //            if (PlayerBotSpec::IsTank(player))
    //            {
    //                float distanceToTank = sServerFacade->GetDistance2d(bot, player);
    //                float distanceToTarget = sServerFacade->GetDistance2d(bot, target);
    //                if (distanceToTank < fleeDistance)
    //                {
    //                    fleeTarget = player;
    //                    fleeDistance = distanceToTank;
    //                }
    //            }
    //        }

    //        if (fleeTarget)
    //            foundFlee = MoveNear(fleeTarget);

    //        if ((!fleeTarget || !foundFlee) && master)
    //        {
    //            foundFlee = MoveNear(master);
    //        }
    //    }
    //}
    //else  // bot is not targeted, try to flee dps/healers
    //{
    //    bool isHealer = PlayerBotSpec::IsHeal(bot);
    //    bool isDps = !isHealer && !PlayerBotSpec::IsTank(bot);
    //    bool isTank = PlayerBotSpec::IsTank(bot);
    //    bool needHealer = !isHealer && AI_VALUE2(uint8, "health", "self target") < 50;
    //    bool isRanged = PlayerBotSpec::IsRanged(bot);

    //    Group* group = bot->GetGroup();
    //    if (group)
    //    {
    //        Unit* fleeTarget = nullptr;
    //        float fleeDistance = botAI->GetRange("shoot") * 1.5f;
    //        Unit* spareTarget = nullptr;
    //        float spareDistance = botAI->GetRange("shoot") * 2.0f;
    //        std::vector<Unit*> possibleTargets;

    //        for (GroupReference* gref = group->GetFirstMember(); gref; gref = gref->next())
    //        {
    //            Player* player = gref->GetSource();
    //            if (!player || player == bot || !player->IsAlive())
    //                continue;

    //            if ((isHealer && PlayerBotSpec::IsHeal(player)) || needHealer)
    //            {
    //                float distanceToHealer = sServerFacade->GetDistance2d(bot, player);
    //                float distanceToTarget = sServerFacade->GetDistance2d(player, target);
    //                if (distanceToHealer < fleeDistance &&
    //                    distanceToTarget >(botAI->GetRange("shoot") / 2 + sPlayerbotAIConfig->followDistance) &&
    //                    (needHealer || player->IsWithinLOSInMap(target)))
    //                {
    //                    fleeTarget = player;
    //                    fleeDistance = distanceToHealer;
    //                    possibleTargets.push_back(fleeTarget);
    //                }
    //            }
    //            else if (isRanged && PlayerBotSpec::IsRanged(player))
    //            {
    //                float distanceToRanged = sServerFacade->GetDistance2d(bot, player);
    //                float distanceToTarget = sServerFacade->GetDistance2d(player, target);
    //                if (distanceToRanged < fleeDistance &&
    //                    distanceToTarget >(botAI->GetRange("shoot") / 2 + sPlayerbotAIConfig->followDistance) &&
    //                    player->IsWithinLOSInMap(target))
    //                {
    //                    fleeTarget = player;
    //                    fleeDistance = distanceToRanged;
    //                    possibleTargets.push_back(fleeTarget);
    //                }
    //            }
    //            // remember any group member in case no one else found
    //            float distanceToFlee = sServerFacade->GetDistance2d(bot, player);
    //            float distanceToTarget = sServerFacade->GetDistance2d(player, target);
    //            if (distanceToFlee < spareDistance &&
    //                distanceToTarget >(botAI->GetRange("shoot") / 2 + sPlayerbotAIConfig->followDistance) &&
    //                player->IsWithinLOSInMap(target))
    //            {
    //                spareTarget = player;
    //                spareDistance = distanceToFlee;
    //                possibleTargets.push_back(fleeTarget);
    //            }
    //        }

    //        if (!possibleTargets.empty())
    //            fleeTarget = possibleTargets[urand(0, possibleTargets.size() - 1)];

    //        if (!fleeTarget)
    //            fleeTarget = spareTarget;

    //        if (fleeTarget)
    //            foundFlee = MoveNear(fleeTarget);

    //        if ((!fleeTarget || !foundFlee) && master && master->IsAlive() && master->IsWithinLOSInMap(target))
    //        {
    //            float distanceToTarget = sServerFacade->GetDistance2d(master, target);
    //            if (distanceToTarget > (botAI->GetRange("shoot") / 2 + sPlayerbotAIConfig->followDistance))
    //                foundFlee = MoveNear(master);
    //        }
    //    }
    //}

    //if ((foundFlee || lastFlee) && bot->GetGroup())
    //{
    //    if (!lastFlee)
    //    {
    //        AI_VALUE(LastMovement&, "last movement").lastFlee = now;
    //    }
    //    else
    //    {
    //        if ((now - lastFlee) > fleeDelay)
    //        {
    //            AI_VALUE(LastMovement&, "last movement").lastFlee = 0;
    //        }
    //        else
    //            return false;
    //    }
    //}

    //FleeManager manager(bot, botAI->GetRange("flee"), bot->GetAngle(target) + M_PI);
    //if (!manager.isUseful())
    //    return false;

    //float rx, ry, rz;
    //if (!manager.CalculateDestination(&rx, &ry, &rz))
    //{
    //    botAI->TellError("Nowhere to flee");
    //    return false;
    //}

    //bool result = MoveTo(target->GetMapId(), rx, ry, rz);

    //if (result)
    //    AI_VALUE(LastMovement&, "last movement").lastFlee = time(nullptr);

    //return result;
}

Position MovementAction::BestPositionForMeleeToFlee(Position pos, float radius)
{
    Unit* currentTarget = AI_VALUE(Unit*, "current target");
    std::vector<CheckAngle> possibleAngles;
    if (currentTarget)
    {
        // Normally, move to left or right is the best position
        bool isTanking = (currentTarget->CanFreeMove()) && (currentTarget->GetVictim() == bot);
        float angle = bot->GetAngle(currentTarget);
        float angleLeft = angle + (float)M_PI / 2;
        float angleRight = angle - (float)M_PI / 2;
        possibleAngles.push_back({ angleLeft, false });
        possibleAngles.push_back({ angleRight, false });
        possibleAngles.push_back({ angle, true });
        if (isTanking)
        {
            possibleAngles.push_back({ angle + (float)M_PI, false });
            possibleAngles.push_back({ bot->GetAngle(&pos) - (float)M_PI, false });
        }
    }
    else
    {
        float angleTo = bot->GetAngle(&pos) - (float)M_PI;
        possibleAngles.push_back({ angleTo, false });
    }
    float farestDis = 0.0f;
    Position bestPos;
    for (CheckAngle& checkAngle : possibleAngles)
    {
        float angle = checkAngle.angle;
        std::list<FleeInfo>& infoList = AI_VALUE(std::list<FleeInfo>&, "recently flee info");
        if (!CheckLastFlee(angle, infoList))
        {
            continue;
        }
        bool strict = checkAngle.strict;
        float fleeDis = std::min(radius + 1.0f, sPlayerbotAIConfig->fleeDistance);
        float dx = bot->GetPositionX() + cos(angle) * fleeDis;
        float dy = bot->GetPositionY() + sin(angle) * fleeDis;
        float dz = bot->GetPositionZ();
        if (!bot->GetMap()->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(),
            bot->GetPositionZ(), dx, dy, dz))
        {
            continue;
        }
        Position fleePos{ dx, dy, dz };
        if (strict && currentTarget &&
            fleePos.GetExactDist(currentTarget) - currentTarget->GetCombatReach() >
            sPlayerbotAIConfig->tooCloseDistance &&
            bot->IsWithinMeleeRange(currentTarget))
        {
            continue;
        }
        if (pos.GetExactDist(fleePos) > farestDis)
        {
            farestDis = pos.GetExactDist(fleePos);
            bestPos = fleePos;
        }
    }
    if (farestDis > 0.0f)
    {
        return bestPos;
    }
    return Position();
}

Position MovementAction::BestPositionForRangedToFlee(Position pos, float radius)
{
    Unit* currentTarget = AI_VALUE(Unit*, "current target");
    std::vector<CheckAngle> possibleAngles;
    float angleToTarget = 0.0f;
    float angleFleeFromCenter = bot->GetAngle(&pos) - (float)M_PI;
    if (currentTarget)
    {
        // Normally, move to left or right is the best position
        angleToTarget = bot->GetAngle(currentTarget);
        float angleLeft = angleToTarget + (float)M_PI / 2;
        float angleRight = angleToTarget - (float)M_PI / 2;
        possibleAngles.push_back({ angleLeft, false });
        possibleAngles.push_back({ angleRight, false });
        possibleAngles.push_back({ angleToTarget + (float)M_PI, true });
        possibleAngles.push_back({ angleToTarget, true });
        possibleAngles.push_back({ angleFleeFromCenter, true });
    }
    else
    {
        possibleAngles.push_back({ angleFleeFromCenter, false });
    }
    float farestDis = 0.0f;
    Position bestPos;
    for (CheckAngle& checkAngle : possibleAngles)
    {
        float angle = checkAngle.angle;
        std::list<FleeInfo>& infoList = AI_VALUE(std::list<FleeInfo>&, "recently flee info");
        if (!CheckLastFlee(angle, infoList))
        {
            continue;
        }
        bool strict = checkAngle.strict;
        float fleeDis = std::min(radius + 1.0f, sPlayerbotAIConfig->fleeDistance);
        float dx = bot->GetPositionX() + cos(angle) * fleeDis;
        float dy = bot->GetPositionY() + sin(angle) * fleeDis;
        float dz = bot->GetPositionZ();
        if (!bot->GetMap()->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(),
            bot->GetPositionZ(), dx, dy, dz))
        {
            continue;
        }
        Position fleePos{ dx, dy, dz };
        if (strict && currentTarget &&
            fleePos.GetExactDist(currentTarget) - currentTarget->GetCombatReach() > sPlayerbotAIConfig->spellDistance)
        {
            continue;
        }
        if (strict && currentTarget &&
            fleePos.GetExactDist(currentTarget) - currentTarget->GetCombatReach() <
            (sPlayerbotAIConfig->tooCloseDistance))
        {
            continue;
        }

        if (pos.GetExactDist(fleePos) > farestDis)
        {
            farestDis = pos.GetExactDist(fleePos);
            bestPos = fleePos;
        }
    }
    if (farestDis > 0.0f)
    {
        return bestPos;
    }
    return Position();
}

bool MovementAction::FleePosition(Position pos, float radius, uint32 minInterval)
{
    std::list<FleeInfo>& infoList = AI_VALUE(std::list<FleeInfo>&, "recently flee info");

    if (!infoList.empty() && infoList.back().timestamp + minInterval > getMSTime())
        return false;

    Position bestPos;
    if (PlayerBotSpec::IsMelee(bot))
    {
        bestPos = BestPositionForMeleeToFlee(pos, radius);
    }
    else
    {
        bestPos = BestPositionForRangedToFlee(pos, radius);
    }
    if (bestPos != Position())
    {
        if (MoveTo(bot->GetMapId(), bestPos.GetPositionX(), bestPos.GetPositionY(), bestPos.GetPositionZ(), false,
            false, true, false, MovementPriority::MOVEMENT_COMBAT))
        {
            uint32 curTS = getMSTime();
            while (!infoList.empty())
            {
                if (infoList.size() > 10 || infoList.front().timestamp + 5000 < curTS)
                {
                    infoList.pop_front();
                }
                else
                {
                    break;
                }
            }
            infoList.push_back({ pos, radius, bot->GetAngle(&bestPos), curTS });
            return true;
        }
    }
    return false;
}

bool MovementAction::CheckLastFlee(float curAngle, std::list<FleeInfo>& infoList)
{
    uint32 curTS = getMSTime();
    curAngle = Position::NormalizeOrientation(curAngle);
    while (!infoList.empty())
    {
        if (infoList.size() > 10 || infoList.front().timestamp + 5000 < curTS)
        {
            infoList.pop_front();
        }
        else
        {
            break;
        }
    }
    for (FleeInfo& info : infoList)
    {
        // more than 5 sec
        if (info.timestamp + 5000 < curTS)
        {
            continue;
        }
        float revAngle = Position::NormalizeOrientation(info.angle + M_PI);
        // angle too close
        if (fabs(revAngle - curAngle) < M_PI / 4)
        {
            return false;
        }
    }
    return true;
}

bool RunAwayAction::Execute(Event event) { return Flee(AI_VALUE(Unit*, "master target")); }

bool SetFacingTargetAction::Execute(Event event)
{
    Unit* target = AI_VALUE(Unit*, "current target");
    if (!target)
        return false;

    if (bot->HasUnitState(UNIT_STATE_IN_FLIGHT))
        return true;

    sServerFacade->SetFacingTo(bot, target);
    botAI->SetNextCheckDelay(sPlayerbotAIConfig->reactDelay);
    return true;
}

bool SetFacingTargetAction::isUseful()
{
    return !AI_VALUE2(bool, "facing", "current target");
}

bool SetFacingTargetAction::isPossible()
{
    if (bot->isFrozen() || bot->IsPolymorphed() || (bot->isDead() && !bot->HasPlayerFlag(PLAYER_FLAGS_GHOST)) ||
        bot->IsBeingTeleported() || bot->HasConfuseAura() || bot->IsCharmed() ||
        bot->HasStunAura() || bot->IsInFlight() ||
        bot->HasUnitState(UNIT_STATE_LOST_CONTROL))
        return false;

    return true;
}

bool MoveFromGroupAction::Execute(Event event)
{
    float distance = atoi(event.getParam().c_str());
    if (!distance)
        distance = 20.0f; // flee distance from config is too small for this
    return MoveFromGroup(distance);
}

bool FleeAction::Execute(Event event)
{
    return MoveAway(AI_VALUE(Unit*, "current target"), sPlayerbotAIConfig->fleeDistance, true);
}

bool FleeAction::isUseful()
{
    if (bot->GetCurrentSpell(CURRENT_CHANNELED_SPELL) != nullptr)
    {
        return false;
    }
    return true;
}

bool CombatFormationMoveAction::CanReposition()
{
    if (getMSTimeDiff(lastMoveTimer, getMSTime()) < moveInterval)
    {
        return false;
    }
    if (bot->GetCurrentSpell(CURRENT_CHANNELED_SPELL) != nullptr)
    {
        return false;
    }
    return true;
}

bool CombatFormationMoveAction::isUseful()
{
    if (!CanReposition() || !bot->IsAlive() || bot->isMoving() ||
        bot->IsNonMeleeSpellCasted(true) || bot->GetVehicle() || bot->GetTransport() || bot->IsInFlight())
        return false;

    float const distance = AI_VALUE(float, "disperse distance");
    // A negative value is the existing disabled setting, not a reason to
    // manufacture a default spread distance for every combat strategy.
    return distance > 0.0f && NearestGroupMember(distance) != nullptr;
}

bool CombatFormationMoveAction::Execute(Event event)
{
    if (!isUseful())
        return false;

    float dis = AI_VALUE(float, "disperse distance");
    if (dis <= 0.0f)
        return false;
    Player* playerToLeave = NearestGroupMember(dis);
    if (playerToLeave && bot->GetExactDist(playerToLeave) < dis)
    {
        if (FleePosition(playerToLeave->GetPosition(), dis, moveInterval))
        {
            lastMoveTimer = getMSTime();
            return true;
        }
    }
    return false;
}

Position CombatFormationMoveAction::AverageGroupPos(float dis, bool ranged, bool self)
{
    float averageX = 0, averageY = 0, averageZ = 0;
    int cnt = 0;
    Group* group = bot->GetGroup();
    if (!group)
    {
        return Position();
    }
    Group::MemberSlotList const& groupSlot = group->GetMemberSlots();
    for (Group::member_citerator itr = groupSlot.begin(); itr != groupSlot.end(); itr++)
    {
        Player* member = ObjectAccessor::FindPlayer(itr->guid);
        if (!member)
            continue;

        if (!self && member == bot)
            continue;

        if (ranged && !PlayerBotSpec::IsRanged(member))
            continue;

        if (!member->IsAlive() || member->GetMapId() != bot->GetMapId() || member->IsCharmed() ||
            sServerFacade->GetDistance2d(bot, member) > dis)
            continue;

        averageX += member->GetPositionX();
        averageY += member->GetPositionY();
        averageZ += member->GetPositionZ();
    }
    averageX /= cnt;
    averageY /= cnt;
    averageZ /= cnt;
    return Position(averageX, averageY, averageZ);
}

float CombatFormationMoveAction::AverageGroupAngle(Unit* from, bool ranged, bool self)
{
    Group* group = bot->GetGroup();
    if (!from || !group)
    {
        return 0.0f;
    }
    // float average = 0.0f;
    float sumX = 0.0f;
    float sumY = 0.0f;
    int cnt = 0;
    Group::MemberSlotList const& groupSlot = group->GetMemberSlots();
    for (Group::member_citerator itr = groupSlot.begin(); itr != groupSlot.end(); itr++)
    {
        Player* member = ObjectAccessor::FindPlayer(itr->guid);
        if (!member)
            continue;

        if (!self && member == bot)
            continue;

        if (ranged && !PlayerBotSpec::IsRanged(member))
            continue;

        if (!member->IsAlive() || member->GetMapId() != bot->GetMapId() || member->IsCharmed() ||
            sServerFacade->GetDistance2d(bot, member) > sPlayerbotAIConfig->sightDistance)
            continue;

        cnt++;
        sumX += member->GetPositionX() - from->GetPositionX();
        sumY += member->GetPositionY() - from->GetPositionY();
    }
    if (cnt == 0)
        return 0.0f;

    // unnecessary division
    // sumX /= cnt;
    // sumY /= cnt;

    return atan2(sumY, sumX);
}

Position CombatFormationMoveAction::GetNearestPosition(const std::vector<Position>& positions)
{
    if (positions.empty())
        return {};

    Position result = positions.front();
    for (const Position& pos : positions)
    {
        if (bot->GetExactDist(pos) < bot->GetExactDist(result))
            result = pos;
    }
    return result;
}

Player* CombatFormationMoveAction::NearestGroupMember(float dis)
{
    float nearestDis = 10000.0f;
    Player* result = nullptr;
    Group* group = bot->GetGroup();
    if (!group)
    {
        return result;
    }
    Group::MemberSlotList const& groupSlot = group->GetMemberSlots();
    for (Group::member_citerator itr = groupSlot.begin(); itr != groupSlot.end(); itr++)
    {
        Player* member = ObjectAccessor::FindPlayer(itr->guid);
        if (!member || !member->IsInWorld() || !member->IsAlive() || member == bot ||
            member->GetMap() != bot->GetMap() || !member->InSamePhase(bot) ||
            member->IsCharmed() || sServerFacade->GetDistance2d(bot, member) > dis)
            continue;
        if (nearestDis > bot->GetExactDist(member))
        {
            result = member;
            nearestDis = bot->GetExactDist(member);
        }
    }
    return result;
}

bool TankFaceAction::Execute(Event event)
{
    Unit* target = AI_VALUE(Unit*, "current target");
    ActionExecutionTrace::Target(target);
    if (!target)
        return ActionExecutionTrace::Fail("tank/no-target");

    if (!bot->GetGroup())
        return ActionExecutionTrace::Fail("tank/no-group");

    if (!bot->IsWithinMeleeRange(target))
        return ActionExecutionTrace::Fail("tank/out-of-melee-range");

    if (target->isMoving())
        return ActionExecutionTrace::Fail("tank/target-moving");

    if (!AI_VALUE2(bool, "has aggro", "current target"))
        return ActionExecutionTrace::Fail("tank/no-aggro");

    float averageAngle = AverageGroupAngle(target, true);

    if (averageAngle == 0.0f)
        return ActionExecutionTrace::Fail("tank/no-group-angle");

    float deltaAngle = Position::NormalizeOrientation(averageAngle - target->GetAngle(bot));
    if (deltaAngle > M_PI)
        deltaAngle -= 2.0f * M_PI; // -PI..PI

    float tolerable = M_PI_2;

    if (fabs(deltaAngle) > tolerable)
        return ActionExecutionTrace::Fail("tank/already-oriented");

    float goodAngle1 = Position::NormalizeOrientation(averageAngle + M_PI * 3 / 5);
    float goodAngle2 = Position::NormalizeOrientation(averageAngle - M_PI * 3 / 5);

    // if dist < bot->GetMeleeRange(target) / 2, target will move backward
    float dist = std::max(bot->GetExactDist(target), bot->GetMeleeRange(target) / 2) - bot->GetCombatReach() - target->GetCombatReach();
    std::vector<Position> availablePos;
    for (float goodAngle : {goodAngle1, goodAngle2})
    {
        float x, y, z;
        target->GetNearPoint(bot, x, y, z, dist, goodAngle);
        if (!bot->GetMap()->CheckCollisionAndGetValidCoords(bot, bot->GetPositionX(), bot->GetPositionY(), bot->GetPositionZ(),
            x, y, z))
            continue;

        // Collision projection can collapse a candidate onto the bot's XY
        // while leaving Z on the water surface. Tank facing needs horizontal
        // repositioning; a height-only change cannot turn the enemy away.
        if (bot->GetExactDist2d(x, y) <= CONTACT_DISTANCE)
            continue;

        std::list<FleeInfo>& infoList = AI_VALUE(std::list<FleeInfo>&, "recently flee info");
        Position pos(x, y, z);
        float angle = bot->GetAngle(&pos);
        if (CheckLastFlee(angle, infoList))
            availablePos.push_back(pos);
    }
    if (availablePos.empty())
        return ActionExecutionTrace::Fail("tank/no-safe-candidate");
    Position nearest = GetNearestPosition(availablePos);
    return MoveTo(bot->GetMapId(), nearest.GetPositionX(), nearest.GetPositionY(), nearest.GetPositionZ(), false, false, false, true, MovementPriority::MOVEMENT_COMBAT);
}
