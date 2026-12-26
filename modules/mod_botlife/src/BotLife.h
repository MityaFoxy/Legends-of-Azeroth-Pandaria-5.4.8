#ifndef _BOTLIFE_H
#define _BOTLIFE_H

#include <cstdint>
#include <functional>
#include <memory>

#include "BotLifeTypes.h"
#include "PlayerbotAIExtension.h"

class PlayerbotAI;

namespace BotLife
{
class LifeSchedule;
struct ScheduleNeeds;

enum class InterruptReason : uint8_t
{
    Disabled,
    NotAllowed,
    PlayerControl,
    Reset,
    Combat,
    CombatHazard,
    Death,
    RecoveryTimeout,
    Teleport,
    OutOfWorld,
    Logout,
    WorldChanged,
    InvalidTarget,
    BudgetExpired
};

class ActivityExecutor
{
public:
    virtual ~ActivityExecutor() = default;

    virtual ActivityType GetType() const = 0;
    virtual void Start(PlayerbotAI& botAI) = 0;
    virtual ActivityResult Update(PlayerbotAI& botAI, uint32_t elapsed) = 0;
    // Release transient control (including owned movement), retain the plan.
    virtual void Pause(PlayerbotAI& botAI) = 0;
    // Revalidate the plan before resuming. False cancels it safely.
    virtual bool Resume(PlayerbotAI& botAI) = 0;
    // Opt-in: retain the plan while native AI releases spirit and recovers the corpse.
    virtual bool SuspendForDeath(PlayerbotAI&) { return false; }
    virtual bool IsDeathRecoveryExpired() const { return false; }
    virtual void Interrupt(PlayerbotAI& botAI, InterruptReason reason) = 0;
    virtual void Finish(PlayerbotAI& botAI, ActivityResult result) = 0;
    // Optional diagnostic reason for a bounded failure; never retained as a pointer.
    virtual char const* FailureReason() const { return nullptr; }
    // True only while a native queue handoff owns the pending world transfer.
    virtual bool AllowsTeleportTransition() const { return false; }
    // True only while the executor still owns its non-combat movement.
    virtual bool ControlsMovement() const { return false; }
    // A deliberate service wait may yield non-combat actions without owning a
    // spline. Never suppress native combat, lifecycle observation or death AI.
    virtual bool HoldsNonCombat() const { return false; }
};

char const* ToString(ActivityType activity);
char const* ToString(ActivityResult result);
char const* ToString(InterruptReason reason);
std::unique_ptr<ActivityExecutor> CreateExecutor(ActivityType activity, uint32_t duration);

class ActivityContext final : public PlayerbotAIExtension
{
public:
    using ExecutorFactory = std::function<std::unique_ptr<ActivityExecutor>(ActivityType, uint32_t)>;
    using SingleRunFactory = std::unique_ptr<ActivityExecutor> (*)(PlayerbotAI&);
    using NeedsReader = ScheduleNeeds (*)(PlayerbotAI&);
    explicit ActivityContext(ExecutorFactory factory = &CreateExecutor, SingleRunFactory singleRun = nullptr,
        NeedsReader needsReader = nullptr);
    ~ActivityContext() override;

    void Observe(PlayerbotAI& botAI) override;
    PlayerbotAIExtensionResult Update(PlayerbotAI& botAI, uint32_t elapsed) override;
    void Reset(PlayerbotAI& botAI) override;
    void Reset(PlayerbotAI& botAI, PlayerbotAIResetReason reason) override;

    ActivityType GetActivity() const { return _activity; }
    bool IsActive() const { return _active; }
    bool IsPaused() const { return _paused; }

private:
    bool CheckLifecycle(PlayerbotAI& botAI);
    bool CheckDeathRecovery(PlayerbotAI& botAI);
    void Stop(PlayerbotAI& botAI, InterruptReason reason);
    void Start(PlayerbotAI& botAI, ActivityType activity, char const* reason, uint32_t duration = 0);
    void Transition(PlayerbotAI& botAI, ActivityType activity, ActivityResult result, char const* reason,
        uint32_t duration = 0);

    ExecutorFactory _factory;
    std::unique_ptr<ActivityExecutor> _executor;
    std::unique_ptr<LifeSchedule> _schedule;
    SingleRunFactory _singleRun;
    NeedsReader _needsReader;
    bool _singleRunConsumed = false;
    ActivityType _activity;
    uint32_t _elapsed;
    bool _active;
    bool _paused = false;
    bool _recoveringFromDeath = false;
    uint32_t _mapId = 0;
    uint32_t _instanceId = 0;
    uint32_t _phaseMask = 0;
};

void LoadConfig();
bool IsOnlyEligibleBot(uint32_t guid);
bool IsEligibleBot(uint32_t guid);
uint32_t EligibleBotCount();
}

#endif
