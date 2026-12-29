#pragma once

#include "Action.h"
#include "PlayerbotAIConfig.h"

class Player;
class PlayerbotAI;
class Unit;
class WorldObject;
class Position;
class ChatHandler;

#define ANGLE_45_DEG (static_cast<float>(M_PI) / 4.f)
#define ANGLE_90_DEG M_PI_2
#define ANGLE_120_DEG (2.f * static_cast<float>(M_PI) / 3.f)

enum class MovementPriority
{
    MOVEMENT_IDLE,
    MOVEMENT_NORMAL,
    MOVEMENT_COMBAT,
    MOVEMENT_FORCED
};

class MovementAction : public Action
{
public:
    MovementAction(PlayerbotAI* botAI, std::string const name);

    bool IsMovingAllowed();
    bool IsMovingAllowed(WorldObject* target);
    // Called before the AI action-delay gate; observes only our own point movement.
    void CheckStuck(uint32 elapsed);

    // -- combat movement
    bool RetreatFromUntargetableAttackers();
    bool ChaseTo(WorldObject* obj, float distance = 0.0f, float angle = 0.0f);
    bool ReachCombatTo(Unit* target, float distance = 0.0f);

protected:
    enum class MoveFailure { None, Route, RecoveryExhausted };
    MoveFailure lastMoveFailure = MoveFailure::None;
    void UpdateMovementState();
    void ClearIdleState();

    // -- Generic movement
    void WaitForReach(float distance);
    float MoveDelay(float distance, bool backwards = false);
    bool MoveTo(uint32 mapId, float x, float y, float z, bool idle = false, bool react = false, bool normal_only = false, bool exact_waypoint = false, MovementPriority priority = MovementPriority::MOVEMENT_NORMAL, bool lessDelay = false, bool backwards = false);
    bool MoveTo(WorldObject* target, float distance = 0.0f, MovementPriority priority = MovementPriority::MOVEMENT_NORMAL);
    bool MoveNear(uint32 mapId, float x, float y, float z, float distance = sPlayerbotAIConfig->contactDistance, MovementPriority priority = MovementPriority::MOVEMENT_NORMAL);
    bool MoveNear(WorldObject* target, float distance = sPlayerbotAIConfig->contactDistance, MovementPriority priority = MovementPriority::MOVEMENT_NORMAL);
    bool MoveAway(Unit* target, float distance = sPlayerbotAIConfig->fleeDistance, bool backwards = false);
    bool MoveFromGroup(float distance);
    bool Move(float angle, float distance);
    bool Flee(Unit* target);
    bool FleePosition(Position pos, float radius, uint32 minInterval = 1000);
    bool CheckLastFlee(float curAngle, std::list<FleeInfo>& infoList);
    Position BestPositionForMeleeToFlee(Position pos, float radius);
    Position BestPositionForRangedToFlee(Position pos, float radius);

    bool IsWaitingForLastMove(MovementPriority priority);
    bool IsMovingAllowed(uint32 mapId, float x, float y, float z);
    bool IsDuplicateMove(uint32 mapId, float x, float y, float z);

    // -- Follow movement
    bool Follow(Unit* target, float distance = sPlayerbotAIConfig->followDistance);
    bool Follow(Unit* target, float distance, float angle);
    float GetFollowAngle();

protected:
    struct CheckAngle
    {
        float angle;
        bool strict;
    };

private:
    // The opt-in query fixture can plan from a recorded position without
    // relocating a player, dispatching movement or exposing a gameplay API.
    friend bool HandleNavigationReplayTest(ChatHandler* handler);
    friend bool HandleNavigationStartMismatchReplayTest(ChatHandler* handler);
    // Per-search evidence; never retained as movement state or used to select a route.
    struct NavigationDiagnostics
    {
        char const* primaryReason = "not-queried";
        uint32 primaryType = 0;
        char const* stage = "not-queried";
        char const* lastReason = "not-queried";
        uint32 lastType = 0;
        G3D::Vector3 queryFrom{0, 0, 0}, queryTo{0, 0, 0};
        float endOffset = -1.0f;
        uint32 mismatchAttempt = 0;
        char const* mismatchStage = "none";
        G3D::Vector3 mismatchFrom{0, 0, 0}, mismatchStart{0, 0, 0};
        uint32 blockedAttempt = 0;
        char const* blockedStage = "none";
        G3D::Vector3 blockedFrom{0, 0, 0}, blockedTo{0, 0, 0};
    };

    struct NavigationPathSearch;
    bool ValidateWaterConnection(G3D::Vector3 const& from, G3D::Vector3 const& to);
    bool ValidateGroundConnection(G3D::Vector3 const& from, G3D::Vector3 const& to);
    Movement::PointsArray SearchForBestPath(float x, float y, float z, bool& usingNavigation,
        bool normalOnly = false, uint32 recoveryAttempt = 0, G3D::Vector3 const* startPosition = nullptr);
    bool CanStartGroundMovement(float x, float y, float z);
    void TrackGroundMovement(float x, float y, float z, bool normalOnly, bool backwards);
    void LogStuckResult(char const* outcome, uint32 attempts, bool warning = true);
    void LogNavigationResult(char const* outcome, char const* reason, uint32 type, uint32 attempts,
        float x, float y, float z, bool warning, NavigationDiagnostics const* diagnostics = nullptr);
};

class MoveRandomAction : public MovementAction
{
public:
    MoveRandomAction(PlayerbotAI* botAI) : MovementAction(botAI, "move random") {}

    bool Execute(Event event) override;
    bool isUseful() override;
    bool isPossible() override;
};

class CombatFormationMoveAction : public MovementAction
{
public:
    CombatFormationMoveAction(PlayerbotAI* botAI, std::string name = "combat formation move", int moveInterval = 1000)
        : MovementAction(botAI, name), moveInterval(moveInterval)
    {
    }

    bool isUseful() override;
    bool Execute(Event event) override;

protected:
    bool CanReposition();
    Position AverageGroupPos(float dis = sPlayerbotAIConfig->sightDistance, bool ranged = false, bool self = false);
    Player* NearestGroupMember(float dis = sPlayerbotAIConfig->sightDistance);
    float AverageGroupAngle(Unit* from, bool ranged = false, bool self = false);
    Position GetNearestPosition(const std::vector<Position>& positions);
    uint32 lastMoveTimer = 0;
    uint32 moveInterval;
};

class TankFaceAction : public CombatFormationMoveAction
{
public:
    TankFaceAction(PlayerbotAI* botAI) : CombatFormationMoveAction(botAI, "tank face") {}

    bool isUseful() override { return CanReposition(); }
    bool Execute(Event event) override;
};

class SetFacingTargetAction : public Action
{
public:
    SetFacingTargetAction(PlayerbotAI* botAI) : Action(botAI, "set facing") {}

    bool Execute(Event event) override;
    bool isUseful() override;
    bool isPossible() override;
};

class MoveFromGroupAction : public MovementAction
{
public:
    MoveFromGroupAction(PlayerbotAI* botAI, std::string const name = "move from group") : MovementAction(botAI, name) {}

    bool Execute(Event event) override;
};

class RunAwayAction : public MovementAction
{
public:
    RunAwayAction(PlayerbotAI* botAI) : MovementAction(botAI, "runaway") {}

    bool Execute(Event event) override;
};

class FleeAction : public MovementAction
{
public:
    FleeAction(PlayerbotAI* botAI, float distance = sPlayerbotAIConfig->spellDistance)
        : MovementAction(botAI, "flee"), distance(distance)
    {
    }

    bool Execute(Event event) override;
    bool isUseful() override;

private:
    float distance;
};
