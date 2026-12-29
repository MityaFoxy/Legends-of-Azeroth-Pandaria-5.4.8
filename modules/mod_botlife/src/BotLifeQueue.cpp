#include "BotLifeQueue.h"
#include "BotLifeConfig.h"

#include "Player.h"
#include "Battleground.h"
#include "BattlegroundMgr.h"
#include "BattlegroundPackets.h"
#include "DBCStores.h"
#include "LFG.h"
#include "LFGMgr.h"
#include "Log.h"
#include "Map.h"
#include "PlayerbotAI.h"
#include "StartingArea.h"
#include "Timer.h"
#include "World.h"
#include "WorldPacket.h"
#include "WorldSession.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <tuple>
#include <utility>
#include <vector>

namespace BotLife
{
namespace
{
constexpr uint32_t BATTLEGROUND_TYPE = uint32_t(BATTLEGROUND_RB);
constexpr uint32_t DUNGEON_QUEUE_MAX_CANDIDATES = 8;

bool EligibleBot(PlayerbotAI& ai)
{
    Player* bot = ai.GetBot();
    return bot && bot->GetSession() && IsEligibleBot(bot->GetGUID().GetCounter()) &&
        !ai.IsRealPlayer() && !ai.HasRealPlayerMaster();
}

bool SharedQueueContext(PlayerbotAI& ai)
{
    Player* bot = ai.GetBot();
    return EligibleBot(ai) && bot->IsInWorld() && !bot->IsDuringRemoveFromWorld() &&
        bot->IsAlive() && !bot->IsInCombat() && !bot->IsBeingTeleported() &&
        !bot->IsInFlight() && !bot->GetTransport() && !bot->GetVehicle() &&
        !bot->InBattleground() && !bot->InArena() && !bot->InBattlegroundQueue() &&
        bot->GetMap() && !bot->GetMap()->Instanceable() && !bot->GetGroup() &&
        !bot->IsUsingLfg() && CanPlayerLeaveStartingArea(bot);
}

void SendBattlemasterJoin(Player& bot, BattlegroundTypeId bgTypeId)
{
    WorldPacket packet(CMSG_BATTLEMASTER_JOIN);
    packet << uint32(0) << uint32(0);
    ObjectGuid const guid{uint64(bgTypeId)};
    for (uint8 index : {1, 7, 0, 3})
        packet.WriteBit(guid[index]);
    packet.WriteBit(false); // AsGroup
    packet.WriteBit(guid[4]);
    packet.WriteBit(true);  // HasRoleMask = !bit
    for (uint8 index : {6, 2, 5})
        packet.WriteBit(guid[index]);
    packet.FlushBits();
    for (uint8 index : {7, 2, 4, 5, 0, 6, 3, 1})
        packet.WriteByteSeq(guid[index]);
    WorldPackets::Battleground::BattlemasterJoin joinPkt(std::move(packet));
    joinPkt.Read();
    bot.GetSession()->HandleBattlemasterJoinOpcode(joinPkt);
}

void AcceptBattlegroundInvite(Player& bot, uint32_t slot)
{
    WorldPacket packet(CMSG_BATTLEFIELD_PORT);
    packet << uint8(1) << uint32(slot) << uint32(0) << uint32(0);
    packet << uint8(0); // Zeroed ObjectGuid: all bytes stay implicit in ReadByteSeq.
    WorldPackets::Battleground::BattlefieldPort portPkt(std::move(packet));
    portPkt.Read();
    bot.GetSession()->HandleBattleFieldPortOpcode(portPkt);
}

void LeaveBattlegroundQueue(Player& bot, BattlegroundQueueTypeId queueType)
{
    if (bot.GetSession() && queueType != BATTLEGROUND_QUEUE_NONE &&
        bot.InBattlegroundQueueForBattlegroundQueueType(queueType))
        sBattlegroundMgr->RemovePlayerFromQueue(&bot, queueType);
}

lfg::LfgRoles DungeonRole(Player const& bot)
{
    switch (bot.GetRoleForGroup())
    {
        case ROLES_TANK: return lfg::PLAYER_ROLE_TANK;
        case ROLES_HEALER: return lfg::PLAYER_ROLE_HEALER;
        default: return lfg::PLAYER_ROLE_DAMAGE;
    }
}

bool BuildDungeonSet(Player const& bot, lfg::LfgDungeonSet& result)
{
    uint32_t const level = bot.GetLevel();
    std::vector<uint32_t> randomIds, specificIds;
    for (uint32_t id = 0; id < sLFGDungeonStore.GetNumRows(); ++id)
    {
        lfg::LFGDungeonData const* dungeon = sLFGMgr->GetLFGDungeon(id);
        if (!dungeon || dungeon->seasonal || dungeon->type == lfg::LFG_TYPE_RAID ||
            dungeon->category == lfg::LFG_CATEGORY_SCENARIO ||
            dungeon->category == lfg::LFG_CATEGORY_LFR ||
            dungeon->category == lfg::LFG_CATEGORY_FLEX)
            continue;
        if (dungeon->minlevel && level < dungeon->minlevel)
            continue;
        if (dungeon->maxlevel && level > dungeon->maxlevel)
            continue;
        if (dungeon->type == lfg::LFG_TYPE_RANDOM)
            randomIds.push_back(id);
        else if (dungeon->type == lfg::LFG_TYPE_DUNGEON || dungeon->type == lfg::LFG_TYPE_HEROIC)
        {
            // Same bounded level band as upstream: do not queue grey expansion dungeons.
            if (dungeon->minlevel && level > uint32_t(dungeon->minlevel) + 10u)
                continue;
            specificIds.push_back(id);
        }
    }
    if (!randomIds.empty())
    {
        std::sort(randomIds.begin(), randomIds.end(), [level](uint32_t left, uint32_t right)
        {
            lfg::LFGDungeonData const* l = sLFGMgr->GetLFGDungeon(left);
            lfg::LFGDungeonData const* r = sLFGMgr->GetLFGDungeon(right);
            int const lGap = l ? std::abs(int(l->minlevel) - int(level)) : std::numeric_limits<int>::max();
            int const rGap = r ? std::abs(int(r->minlevel) - int(level)) : std::numeric_limits<int>::max();
            return std::make_tuple(lGap, left) < std::make_tuple(rGap, right);
        });
        result.insert(randomIds.front());
        return true;
    }
    if (specificIds.empty())
        return false;
    std::sort(specificIds.begin(), specificIds.end(), [level](uint32_t left, uint32_t right)
    {
        lfg::LFGDungeonData const* l = sLFGMgr->GetLFGDungeon(left);
        lfg::LFGDungeonData const* r = sLFGMgr->GetLFGDungeon(right);
        int const lGap = l ? std::abs(int(l->minlevel) - int(level)) : std::numeric_limits<int>::max();
        int const rGap = r ? std::abs(int(r->minlevel) - int(level)) : std::numeric_limits<int>::max();
        return std::make_tuple(lGap, left) < std::make_tuple(rGap, right);
    });
    size_t const count = std::min<size_t>(specificIds.size(), DUNGEON_QUEUE_MAX_CANDIDATES);
    result.insert(specificIds.begin(), specificIds.begin() + static_cast<std::vector<uint32_t>::difference_type>(count));
    return true;
}

void LeaveDungeonQueues(Player& bot)
{
    if (!bot.GetSession() || !sLFGMgr)
        return;
    std::vector<uint32_t> queues;
    if (lfg::PlayerQueueDataMap const* all = sLFGMgr->GetPlayerQueues(bot.GetGUID()))
        for (auto const& [queueId, data] : *all)
            if (data.State == lfg::LFG_STATE_QUEUED || data.State == lfg::LFG_STATE_ROLECHECK ||
                data.State == lfg::LFG_STATE_PROPOSAL)
                queues.push_back(queueId);
    for (uint32_t queueId : queues)
        sLFGMgr->LeaveLfg(bot.GetGUID(), queueId);
}

class BattlegroundQueueExecutor final : public ActivityExecutor
{
public:
    explicit BattlegroundQueueExecutor(uint32_t duration) : _duration(duration) { }
    ActivityType GetType() const override { return ActivityType::Battleground; }

    void Start(PlayerbotAI& ai) override
    {
        _elapsed = 0;
        _result = ActivityResult::Failed;
        _accepted = false;
        _queueType = BattlegroundMgr::BGQueueTypeId(BattlegroundTypeId(BATTLEGROUND_TYPE), 0);
        Player* bot = ai.GetBot();
        if (!GetScheduleSettings().battlegroundEnabled)
        {
            End(ai, "bg-disabled");
            return;
        }
        if (!bot || !SharedQueueContext(ai))
        {
            End(ai, "bg-invalid-context");
            return;
        }
        if (bot->GetLevel() < 10 || !bot->GetBGAccessByLevel(BattlegroundTypeId(BATTLEGROUND_TYPE)))
        {
            End(ai, "bg-level-or-access");
            return;
        }
        Battleground* bg = sBattlegroundMgr->GetBattlegroundTemplate(BattlegroundTypeId(BATTLEGROUND_TYPE));
        if (!bg || !bot->HasFreeBattlegroundQueueId() || bot->HasAura(26013) ||
            bot->HasAura(lfg::LFG_SPELL_DUNGEON_DESERTER))
        {
            End(ai, "bg-unavailable-or-deserter");
            return;
        }
        SendBattlemasterJoin(*bot, BattlegroundTypeId(BATTLEGROUND_TYPE));
        if (!bot->InBattlegroundQueueForBattlegroundQueueType(_queueType))
        {
            End(ai, "bg-queue-rejected");
            return;
        }
        _result = ActivityResult::Running;
        TC_LOG_INFO("playerbots.botlife", "BotLife battleground guid={} event=queue type={} budget_ms={}",
            bot->GetGUID().GetCounter(), BATTLEGROUND_TYPE, _duration);
    }

    ActivityResult Update(PlayerbotAI& ai, uint32_t elapsed) override
    {
        if (_result != ActivityResult::Running)
            return _result;
        Player* bot = ai.GetBot();
        if (!bot || !EligibleBot(ai))
            return End(ai, "bg-invalid-context");
        _elapsed += std::min(elapsed, std::numeric_limits<uint32_t>::max() - _elapsed);
        if (bot->InBattleground())
            return End(ai, "bg-entered");
        if (bot->InBattlegroundQueueForBattlegroundQueueType(_queueType))
        {
            if (bot->IsInvitedForBattlegroundQueueType(_queueType) && !_accepted)
            {
                uint32_t const slot = bot->GetBattlegroundQueueIndex(_queueType);
                if (slot >= PLAYER_MAX_BATTLEGROUND_QUEUES)
                {
                    LeaveBattlegroundQueue(*bot, _queueType);
                    return End(ai, "bg-invalid-slot");
                }
                _accepted = true;
                AcceptBattlegroundInvite(*bot, slot);
                TC_LOG_INFO("playerbots.botlife", "BotLife battleground guid={} event=accept slot={}",
                    bot->GetGUID().GetCounter(), slot);
                return ActivityResult::Running;
            }
            if (_elapsed >= _duration)
            {
                LeaveBattlegroundQueue(*bot, _queueType);
                return End(ai, "bg-queue-timeout");
            }
            return ActivityResult::Running;
        }
        if (_accepted)
        {
            if (_elapsed >= _duration)
                return End(ai, "bg-transfer-timeout");
            return ActivityResult::Running; // Teleport acknowledgement owns the next map transition.
        }
        return End(ai, "bg-queue-lost");
    }

    void Pause(PlayerbotAI&) override { }
    bool Resume(PlayerbotAI& ai) override { return _result == ActivityResult::Running && EligibleBot(ai); }
    bool AllowsTeleportTransition() const override { return _result == ActivityResult::Running && _accepted; }
    void Interrupt(PlayerbotAI& ai, InterruptReason reason) override
    {
        Player* bot = ai.GetBot();
        if (bot && !_accepted && !bot->InBattleground())
            LeaveBattlegroundQueue(*bot, _queueType);
        _result = ActivityResult::Failed;
        TC_LOG_INFO("playerbots.botlife", "BotLife battleground guid={} event=cancel reason={}",
            bot ? bot->GetGUID().GetCounter() : 0, ToString(reason));
    }
    void Finish(PlayerbotAI& ai, ActivityResult result) override
    {
        Player* bot = ai.GetBot();
        if (bot && result == ActivityResult::Running && !_accepted && !bot->InBattleground())
            LeaveBattlegroundQueue(*bot, _queueType);
    }
    bool ControlsMovement() const override { return false; }
    bool HoldsNonCombat() const override { return false; }

private:
    ActivityResult End(PlayerbotAI& ai, char const* reason)
    {
        _result = std::strcmp(reason, "bg-entered") == 0 ? ActivityResult::Completed : ActivityResult::Failed;
        TC_LOG_INFO("playerbots.botlife", "BotLife battleground guid={} event=finish result={} reason={} duration_ms={}",
            ai.GetBot() ? ai.GetBot()->GetGUID().GetCounter() : 0, ToString(_result), reason, _elapsed);
        return _result;
    }
    uint32_t _duration, _elapsed = 0;
    BattlegroundQueueTypeId _queueType = BATTLEGROUND_QUEUE_NONE;
    bool _accepted = false;
    ActivityResult _result = ActivityResult::Failed;
};

class DungeonQueueExecutor final : public ActivityExecutor
{
public:
    explicit DungeonQueueExecutor(uint32_t duration) : _duration(duration) { }
    ActivityType GetType() const override { return ActivityType::Dungeon; }

    void Start(PlayerbotAI& ai) override
    {
        _elapsed = 0;
        _result = ActivityResult::Failed;
        _acceptedProposal = 0;
        _queueId = 0;
        Player* bot = ai.GetBot();
        if (!GetScheduleSettings().dungeonEnabled)
        {
            End(ai, "dungeon-disabled");
            return;
        }
        if (!bot || !SharedQueueContext(ai))
        {
            End(ai, "dungeon-invalid-context");
            return;
        }
        if (bot->GetLevel() < 15 || !sLFGMgr->isOptionEnabled(lfg::LFG_OPTION_ENABLE_DUNGEON_FINDER) ||
            bot->HasAura(lfg::LFG_SPELL_DUNGEON_DESERTER) || bot->HasAura(lfg::LFG_SPELL_DUNGEON_COOLDOWN))
        {
            End(ai, "dungeon-unavailable-or-deserter");
            return;
        }
        lfg::LfgDungeonSet dungeons;
        if (!BuildDungeonSet(*bot, dungeons))
        {
            End(ai, "no-eligible-dungeon");
            return;
        }
        sLFGMgr->JoinLfg(bot, DungeonRole(*bot), dungeons, "botlife");
        lfg::LfgState const state = sLFGMgr->GetActiveState(bot->GetGUID());
        if (state == lfg::LFG_STATE_NONE)
        {
            End(ai, "dungeon-join-rejected");
            return;
        }
        _queueId = sLFGMgr->GetActiveQueueId(bot->GetGUID());
        _result = ActivityResult::Running;
        TC_LOG_INFO("playerbots.botlife", "BotLife dungeon guid={} event=queue queue_id={} dungeons={} role={} budget_ms={}",
            bot->GetGUID().GetCounter(), _queueId, dungeons.size(), uint32_t(DungeonRole(*bot)), _duration);
    }

    ActivityResult Update(PlayerbotAI& ai, uint32_t elapsed) override
    {
        if (_result != ActivityResult::Running)
            return _result;
        Player* bot = ai.GetBot();
        if (!bot || !EligibleBot(ai))
            return End(ai, "dungeon-invalid-context");
        _elapsed += std::min(elapsed, std::numeric_limits<uint32_t>::max() - _elapsed);
        if (bot->InBattleground() || bot->InArena() || (bot->GetMap() && bot->GetMap()->Instanceable()))
            return End(ai, "dungeon-found");
        lfg::LfgState const state = sLFGMgr->GetActiveState(bot->GetGUID());
        uint32_t const proposalId = sLFGMgr->GetProposalId(bot->GetGUID());
        if (proposalId)
        {
            if (_acceptedProposal == proposalId)
                return ActivityResult::Running;
            if (bot->IsInCombat() || !bot->IsAlive() || bot->IsBeingTeleported())
            {
                sLFGMgr->UpdateProposal(proposalId, bot->GetGUID(), false);
                LeaveDungeonQueues(*bot);
                return End(ai, "dungeon-proposal-declined");
            }
            _acceptedProposal = proposalId;
            sLFGMgr->UpdateProposal(proposalId, bot->GetGUID(), true);
            TC_LOG_INFO("playerbots.botlife", "BotLife dungeon guid={} event=proposal-accept proposal={}",
                bot->GetGUID().GetCounter(), proposalId);
            return ActivityResult::Running;
        }
        if (state == lfg::LFG_STATE_FINISHED_DUNGEON || state == lfg::LFG_STATE_BOOT)
            return End(ai, "dungeon-found");
        if (state == lfg::LFG_STATE_DUNGEON)
        {
            // The native LFG core teleports immediately after forming the
            // group. Wait boundedly for its transfer acknowledgement; the
            // ActivityContext instanced-world guard then takes over.
            if (_elapsed >= _duration)
                return End(ai, "dungeon-transfer-timeout");
            return ActivityResult::Running;
        }
        if (state == lfg::LFG_STATE_NONE)
            return End(ai, "dungeon-queue-lost");
        if (_acceptedProposal)
            _acceptedProposal = 0; // Previous proposal failed; core restored the queue.
        if (_elapsed >= _duration)
        {
            LeaveDungeonQueues(*bot);
            return End(ai, "dungeon-queue-timeout");
        }
        return ActivityResult::Running;
    }

    void Pause(PlayerbotAI&) override { }
    bool Resume(PlayerbotAI& ai) override { return _result == ActivityResult::Running && EligibleBot(ai); }
    bool AllowsTeleportTransition() const override
    {
        return _result == ActivityResult::Running && _acceptedProposal != 0;
    }
    void Interrupt(PlayerbotAI& ai, InterruptReason reason) override
    {
        Player* bot = ai.GetBot();
        if (bot && !bot->InBattleground() &&
            !(_acceptedProposal && bot->IsBeingTeleported()) &&
            bot->GetMap() && !bot->GetMap()->Instanceable())
            LeaveDungeonQueues(*bot);
        _result = ActivityResult::Failed;
        TC_LOG_INFO("playerbots.botlife", "BotLife dungeon guid={} event=cancel reason={}",
            bot ? bot->GetGUID().GetCounter() : 0, ToString(reason));
    }
    void Finish(PlayerbotAI& ai, ActivityResult result) override
    {
        Player* bot = ai.GetBot();
        if (bot && result == ActivityResult::Running && !bot->InBattleground() &&
            !(_acceptedProposal && bot->IsBeingTeleported()) &&
            bot->GetMap() && !bot->GetMap()->Instanceable())
            LeaveDungeonQueues(*bot);
    }
    bool ControlsMovement() const override { return false; }
    bool HoldsNonCombat() const override { return false; }

private:
    ActivityResult End(PlayerbotAI& ai, char const* reason)
    {
        _result = std::strcmp(reason, "dungeon-found") == 0
            ? ActivityResult::Completed : ActivityResult::Failed;
        TC_LOG_INFO("playerbots.botlife", "BotLife dungeon guid={} event=finish result={} reason={} duration_ms={}",
            ai.GetBot() ? ai.GetBot()->GetGUID().GetCounter() : 0, ToString(_result), reason, _elapsed);
        return _result;
    }
    uint32_t _duration, _elapsed = 0, _queueId = 0, _acceptedProposal = 0;
    ActivityResult _result = ActivityResult::Failed;
};
}

bool IsGroupQueueActivity(ActivityType activity)
{
    return activity == ActivityType::Battleground || activity == ActivityType::Dungeon;
}

std::unique_ptr<ActivityExecutor> CreateGroupQueueExecutor(ActivityType activity, uint32_t duration)
{
    if (activity == ActivityType::Battleground)
        return std::make_unique<BattlegroundQueueExecutor>(duration);
    if (activity == ActivityType::Dungeon)
        return std::make_unique<DungeonQueueExecutor>(duration);
    return nullptr;
}
}
