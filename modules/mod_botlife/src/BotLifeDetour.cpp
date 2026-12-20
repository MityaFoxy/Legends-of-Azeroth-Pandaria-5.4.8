#include "BotLifeSafety.h"
#include "Map.h"
#include "Player.h"
#include "Timer.h"
#include "Log.h"
#include <algorithm>
#include <cmath>
#include <string_view>

namespace BotLife
{
namespace
{
constexpr float MaxLocalRise = 20.0f;

bool ProjectLocalPoint(Player const& bot, SafetyPoint& point)
{
    float const referenceZ = point.z;
    float ground = INVALID_HEIGHT;
    bot.UpdateAllowedPositionZ(point.x, point.y, point.z, &ground);
    if (!(ground > INVALID_HEIGHT))
    {
        // A probe seeded at swimming height can start below a rising bank.
        // Search down from the allowed rise only when this layer had no floor.
        point.z = referenceZ + MaxLocalRise;
        bot.UpdateAllowedPositionZ(point.x, point.y, point.z, &ground);
    }
    return ground > INVALID_HEIGHT && std::isfinite(point.z);
}
}

std::optional<QuestSpawn> QuestSafety::FindDetour(QuestSpawn const& target)
{
    SafetyPoint const from{_bot.GetPositionX(), _bot.GetPositionY(), _bot.GetPositionZ()};
    SafetyPoint const requested{target.x, target.y, target.z};
    // Retain failed variants across update ticks. Replan only for a materially
    // different destination/origin, or after the exhausted-search cooldown.
    if (!_detourSearch || _detourTarget != target.guid ||
        SegmentDistanceSquared(requested, _detourGoal, _detourGoal) > 100 ||
        SegmentDistanceSquared(from, _detourOrigin, _detourOrigin) > 100 ||
        (_detourStage >= 5 && GetMSTimeDiffToNow(_detourAt) >= 60000))
    {
        _detourSearch = true;
        _detourTarget = target.guid;
        _detourGoal = requested;
        _detourOrigin = from;
        _detourStage = 0;
        _detourPending = true;
    }
    if (_detourStage >= 5)
    {
        _detourPending = false;
        return std::nullopt;
    }
    if (_detourChecked && GetMSTimeDiffToNow(_detourAt) < 5000)
        return std::nullopt;
    _detourChecked = true;
    _detourAt = getMSTime();
    uint32_t const intended = _target;
    // Revalidate this exact goal: never turn a target-neighbour, readiness or
    // repeated-defeat rejection into permission by walking around it.
    bool const preflightSafe = CanApproach(target);
    bool const failedActual = _failedSpline && _failedSpline->target == intended &&
        GetMSTimeDiffToNow(_failedSpline->at) < 30000 &&
        SegmentDistanceSquared(from, _failedSpline->origin, _failedSpline->origin) <= 100 &&
        SegmentDistanceSquared(_approachGoal, _failedSpline->goal, _failedSpline->goal) <= 100;
    if ((preflightSafe && !failedActual) || (!preflightSafe &&
        std::string_view(_reason) != "hostile-on-route" && std::string_view(_reason) != "repeated-defeat-area-route"))
    {
        _detourPending = false;
        return std::nullopt;
    }
    uint32_t const blocker = preflightSafe ? _failedSpline->blocker : _blocker;
    LocalThreat threat{blocker, preflightSafe ? _failedSpline->hazard : _hazard,
        preflightSafe ? _failedSpline->radius : _hazardRadius, true};
    if (preflightSafe)
    {
        auto current = std::find_if(_threats.begin(), _threats.end(), [blocker](auto const& t) { return t.spawn == blocker; });
        if (current == _threats.end())
        {
            _failedSpline.reset();
            _detourPending = false;
            return std::nullopt;
        }
        threat = *current;
    }
    SafetyPoint const goal = _approachGoal; // CanApproach resolved any live patrol/NPC.
    float const dx = goal.x - from.x, dy = goal.y - from.y;
    float const length = std::hypot(dx, dy);
    if (!std::isfinite(length) || length < 1 || !std::isfinite(threat.radius))
    {
        _detourPending = false;
        return std::nullopt;
    }
    uint32_t const stage = _detourStage++;
    _detourPending = _detourStage < 5;
    float const base = std::max(20.0f, threat.radius * 2.0f + 8.0f);
    float const offset = base * (stage == 1 ? 1.5f : stage >= 2 ? 2.0f : 1.0f);
    // A dense navigation query normally samples half-metre steps and holds 200
    // points. A distant quest giver is outside the reach of a single such leg.
    bool const distantNpc = !intended && target.entry && !target.isGameObject && length > 100.0f;
    constexpr float LocalLeg = 45.0f;
    float const threatStartDistance = SegmentDistanceSquared(threat.position, from, from);
    bool const startsInsideThreat = threatStartDistance <= threat.radius * threat.radius;
    auto tryWaypoint = [&](SafetyPoint point, float side) -> std::optional<QuestSpawn>
    {
        if (stage == 4 && startsInsideThreat && SegmentDistanceSquared(threat.position, point, point) <=
            threatStartDistance + 100)
            return std::nullopt;
        if (distantNpc && stage != 4)
        {
            if (!ProjectLocalPoint(_bot, point))
                return std::nullopt;
        }
        else
            _bot.UpdateAllowedPositionZ(point.x, point.y, point.z);
        // Local probes only; terrain projection is not itself proof of access.
        if (!std::isfinite(point.x + point.y + point.z) ||
            SegmentDistanceSquared(point, from, from) > 180 * 180 ||
            std::abs(point.z - from.z) > MaxLocalRise)
            return std::nullopt;
        _target = 0; // The first leg must not pull even the intended quest mob.
        bool const first = SafeNavigationLeg(from, point);
        _target = intended;
        if (!first)
            return std::nullopt;
        if (stage != 4)
        {
            SafetyPoint exit = goal;
            float const remaining = std::hypot(goal.x - point.x, goal.y - point.y);
            if (distantNpc && remaining > LocalLeg)
            {
                // Verify a complete local path out of the detour. The executor
                // travels only to the waypoint, then checks the real NPC again.
                exit = {point.x + (goal.x - point.x) * LocalLeg / remaining,
                    point.y + (goal.y - point.y) * LocalLeg / remaining, point.z};
                if (!ProjectLocalPoint(_bot, exit) || std::abs(exit.z - point.z) > MaxLocalRise ||
                    SegmentDistanceSquared(goal, exit, exit) >= SegmentDistanceSquared(goal, from, from))
                    return std::nullopt;
            }
            if (!SafeNavigationLeg(point, exit))
                return std::nullopt;
        }
        _detourPending = false;
        TC_LOG_INFO("playerbots.botlife", "BotLife detour guid={} event=planned blocker={} stage={} exploratory={} side={} waypoint=({},{},{}) goal=({},{},{})",
            _bot.GetGUID().GetCounter(), blocker, stage, stage == 4, side, point.x, point.y, point.z, goal.x, goal.y, goal.z);
        return QuestSpawn{0, 0, target.mapId, target.phaseMask, point.x, point.y, point.z};
    };
    if (stage == 4)
    {
        // Bounded exploratory waypoint from a pocket of overlapping aggro
        // radii. Continuation is replanned from the reached waypoint. Probe
        // deterministic directions from the goal direction around to the
        // retreat direction so a safe sideways/forward gap is preferred over
        // endlessly walking back from the same pack.
        float const awayX = -dx / length, awayY = -dy / length;
        float const escape = std::max(20.0f, threat.radius + 8.0f);
        float const distances[] = {std::max(60.0f, threat.radius * 3.0f + 8.0f), escape};
        float const angles[] = {180.0f, 150.0f, -150.0f, 120.0f, -120.0f, 90.0f, -90.0f,
            60.0f, -60.0f, 30.0f, -30.0f, 0.0f};
        for (float degrees : angles)
            for (float distance : distances)
            {
                float const angle = degrees * 3.14159265358979323846f / 180.0f;
                float const cosine = std::cos(angle), sine = std::sin(angle);
                SafetyPoint const point{from.x + (awayX * cosine - awayY * sine) * distance,
                    from.y + (awayX * sine + awayY * cosine) * distance, from.z};
                if (auto found = tryWaypoint(point, degrees < 0 ? -1.0f : degrees > 0 ? 1.0f : 0.0f))
                    return found;
            }
    }
    else
        for (float side : {-1.0f, 1.0f})
        {
            SafetyPoint point{threat.position.x - side * dy / length * offset,
                threat.position.y + side * dx / length * offset, threat.position.z};
            if (stage == 3) // Angled alternatives, behind the blocking pack.
            {
                point.x -= dx / length * base;
                point.y -= dy / length * base;
            }
            else if (distantNpc)
            {
                // Near a shore or a bend the mesh may travel much farther than
                // the chord to the flank. Approach it in bounded sections.
                float const flankDistance = std::hypot(point.x - from.x, point.y - from.y);
                if (flankDistance > LocalLeg)
                    point = {from.x + (point.x - from.x) * LocalLeg / flankDistance,
                        from.y + (point.y - from.y) * LocalLeg / flankDistance, from.z};
            }
            if (auto found = tryWaypoint(point, side))
                return found;
        }
    _target = intended;
    TC_LOG_INFO("playerbots.botlife", "BotLife detour guid={} event=search-blocked blocker={} stage={} pending={} goal=({},{},{})",
        _bot.GetGUID().GetCounter(), blocker, stage, _detourPending, goal.x, goal.y, goal.z);
    return std::nullopt;
}
}
