#!/usr/bin/env python3
"""Compile production BotLifeQueue executors against native-handler doubles."""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
compiler = sys.argv[2]
queue_source = (root / "modules/mod_botlife/src/BotLifeQueue.cpp").read_text()

production = "\n".join(line for line in queue_source.splitlines()
                       if not line.startswith("#"))

mocks = r'''
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

using uint8 = uint8_t;
using uint32 = uint32_t;
using uint64 = uint64_t;
using uint32_t = uint32_t;
template <typename... Args>
inline void QueueLogSink(Args const&...) { }
#define TC_LOG_INFO(...) QueueLogSink(__VA_ARGS__)

constexpr int CMSG_BATTLEMASTER_JOIN = 1;
constexpr int CMSG_BATTLEFIELD_PORT = 2;
constexpr uint32 PLAYER_MAX_BATTLEGROUND_QUEUES = 2;
constexpr uint32 BATTLEGROUND_RB = 32;
constexpr uint32 BATTLEGROUND_QUEUE_NONE = 0;
constexpr uint32 BATTLEGROUND_QUEUE_RB = 9;
using BattlegroundTypeId = uint32;
using BattlegroundQueueTypeId = uint32;

enum Roles { ROLES_DEFAULT = 0, ROLES_HEALER = 1, ROLES_DPS = 2, ROLES_TANK = 3 };

struct ObjectGuid
{
    uint8 bytes[8]{};
    ObjectGuid() = default;
    explicit ObjectGuid(uint64 value) { for (int i = 0; i < 8; ++i) bytes[i] = uint8((value >> (8 * i)) & 0xff); }
    uint8& operator[](int i) { return bytes[i]; }
    uint8 operator[](int i) const { return bytes[i]; }
    uint32 GetCounter() const
    {
        return uint32(bytes[0]) | (uint32(bytes[1]) << 8) |
            (uint32(bytes[2]) << 16) | (uint32(bytes[3]) << 24);
    }
};

struct Guid
{
    uint32 value = 14;
    uint32 GetCounter() const { return value; }
    bool IsGroup() const { return false; }
};

class WorldPacket
{
public:
    int opcode = 0;
    std::vector<uint8> data;
    size_t rpos = 0;
    int bitpos = 8;
    uint8 curbit = 0;

    explicit WorldPacket(int op) : opcode(op) { }
    WorldPacket(WorldPacket&&) = default;

    template <typename T>
    WorldPacket& operator<<(T value)
    {
        uint8 raw[sizeof(T)];
        std::memcpy(raw, &value, sizeof(T));
        data.insert(data.end(), raw, raw + sizeof(T));
        return *this;
    }
    void WriteBit(bool bit)
    {
        --bitpos;
        if (bit)
            curbit |= uint8(1u << bitpos);
        if (bitpos == 0)
        {
            data.push_back(curbit);
            bitpos = 8;
            curbit = 0;
        }
    }
    void FlushBits()
    {
        if (bitpos == 8)
            return;
        data.push_back(curbit);
        bitpos = 8;
        curbit = 0;
    }
    void WriteByteSeq(uint8 value)
    {
        if (value)
            data.push_back(uint8(value ^ 1));
    }
    bool ReadBit()
    {
        ++bitpos;
        if (bitpos > 7)
        {
            assert(rpos < data.size());
            curbit = data[rpos++];
            bitpos = 0;
        }
        return ((curbit >> (7 - bitpos)) & 1) != 0;
    }
    void ReadByteSeq(uint8& value)
    {
        if (value)
        {
            assert(rpos < data.size());
            value ^= data[rpos++];
        }
    }
    template <typename T>
    void Read(T& value)
    {
        assert(rpos + sizeof(T) <= data.size());
        std::memcpy(&value, data.data() + rpos, sizeof(T));
        rpos += sizeof(T);
    }
    template <typename T>
    void read_skip()
    {
        T value{};
        Read(value);
    }
};

namespace WorldPackets
{
namespace Battleground
{
class BattlemasterJoin
{
public:
    explicit BattlemasterJoin(WorldPacket&& packet) : packet(std::move(packet)) { }
    WorldPacket packet;
    bool AsGroup = false, HasRoleMask = false;
    ObjectGuid Guid;
    uint8 RoleMask = 0;
    void Read()
    {
        for (int i = 0; i < 2; ++i)
            packet.read_skip<uint32>();
        uint8 g[8]{};
        g[1] = packet.ReadBit();
        g[7] = packet.ReadBit();
        g[0] = packet.ReadBit();
        g[3] = packet.ReadBit();
        AsGroup = packet.ReadBit();
        g[4] = packet.ReadBit();
        HasRoleMask = !packet.ReadBit();
        g[6] = packet.ReadBit();
        g[2] = packet.ReadBit();
        g[5] = packet.ReadBit();
        for (uint8 index : {7, 2, 4, 5, 0, 6, 3, 1})
            packet.ReadByteSeq(g[index]);
        for (int i = 0; i < 8; ++i)
            Guid[i] = g[i];
        if (HasRoleMask)
            packet.Read(RoleMask);
    }
};
class BattlefieldPort
{
public:
    explicit BattlefieldPort(WorldPacket&& packet) : packet(std::move(packet)) { }
    WorldPacket packet;
    uint8 Action = 0;
    uint32 QueueSlot = 0, Id = 0, Time = 0;
    ObjectGuid Guid;
    void Read()
    {
        packet.Read(Action);
        packet.Read(QueueSlot);
        packet.Read(Id);
        packet.Read(Time);
        uint8 g[8]{};
        g[6] = packet.ReadBit();
        g[4] = packet.ReadBit();
        g[2] = packet.ReadBit();
        g[5] = packet.ReadBit();
        g[0] = packet.ReadBit();
        g[1] = packet.ReadBit();
        g[7] = packet.ReadBit();
        g[3] = packet.ReadBit();
        for (uint8 index : {2, 5, 3, 0, 7, 4, 6, 1})
            packet.ReadByteSeq(g[index]);
        for (int i = 0; i < 8; ++i)
            Guid[i] = g[i];
    }
};
}
}

namespace lfg
{
enum LfgRoles
{
    PLAYER_ROLE_NONE = 0, PLAYER_ROLE_LEADER = 1, PLAYER_ROLE_TANK = 2,
    PLAYER_ROLE_HEALER = 4, PLAYER_ROLE_DAMAGE = 8
};
enum LfgState
{
    LFG_STATE_NONE, LFG_STATE_ROLECHECK, LFG_STATE_QUEUED, LFG_STATE_PROPOSAL,
    LFG_STATE_BOOT, LFG_STATE_DUNGEON, LFG_STATE_FINISHED_DUNGEON
};
enum LfgCategory
{
    LFG_CATEGORY_NONE = 0, LFG_CATEGORY_DUNGEON = 1, LFG_CATEGORY_LFR = 2,
    LFG_CATEGORY_SCENARIO = 3, LFG_CATEGORY_FLEX = 4
};
enum LfgType
{
    LFG_TYPE_NONE = 0, LFG_TYPE_DUNGEON = 1, LFG_TYPE_RAID = 2,
    LFG_TYPE_HEROIC = 5, LFG_TYPE_RANDOM = 6
};
constexpr uint32 LFG_OPTION_ENABLE_DUNGEON_FINDER = 0x01;
constexpr uint32 LFG_SPELL_DUNGEON_COOLDOWN = 71328;
constexpr uint32 LFG_SPELL_DUNGEON_DESERTER = 71041;
using LfgDungeonSet = std::set<uint32>;
struct PlayerQueueData { LfgState State = LFG_STATE_NONE; };
using PlayerQueueDataMap = std::map<uint32, PlayerQueueData>;
struct LFGDungeonData
{
    uint32 id = 0;
    uint32 minlevel = 0, maxlevel = 0;
    uint8 type = 0;
    LfgCategory category = LFG_CATEGORY_NONE;
    bool seasonal = false;
};
}

struct PlayerbotAI;
class Player;
class WorldSession;

namespace BotLife
{
enum class ActivityType : uint8
{
    Free, Quest, Town, Rest, Leisure, Walk, Battleground, Dungeon
};
enum class ActivityResult : uint8 { Running, Completed, TemporarilyBlocked, Failed };
enum class InterruptReason : uint8
{
    Disabled, NotAllowed, PlayerControl, Reset, Combat, CombatHazard, Death,
    RecoveryTimeout, Teleport, OutOfWorld, Logout, WorldChanged, InvalidTarget, BudgetExpired
};
inline char const* ToString(ActivityType) { return "activity"; }
inline char const* ToString(ActivityResult) { return "result"; }
inline char const* ToString(InterruptReason) { return "reason"; }
struct ScheduleSettings { bool battlegroundEnabled = false, dungeonEnabled = false; };
inline ScheduleSettings queueSettings;
inline ScheduleSettings const& GetScheduleSettings() { return queueSettings; }
inline bool IsEligibleBot(uint32 guid) { return guid != 0; }

class ActivityExecutor
{
public:
    virtual ~ActivityExecutor() = default;
    virtual ActivityType GetType() const = 0;
    virtual void Start(PlayerbotAI&) = 0;
    virtual ActivityResult Update(PlayerbotAI&, uint32) = 0;
    virtual void Pause(PlayerbotAI&) = 0;
    virtual bool Resume(PlayerbotAI&) = 0;
    virtual void Interrupt(PlayerbotAI&, InterruptReason) = 0;
    virtual void Finish(PlayerbotAI&, ActivityResult) = 0;
    virtual bool AllowsTeleportTransition() const { return false; }
    virtual bool ControlsMovement() const { return false; }
    virtual bool HoldsNonCombat() const { return false; }
};
}

struct Map
{
    bool instanceable = false;
    bool Instanceable() const { return instanceable; }
};

class Player
{
public:
    Guid guid;
    WorldSession* session = nullptr;
    bool hasSession = true;
    bool inWorld = true, removing = false, alive = true, combat = false;
    bool teleport = false, inFlight = false, inBg = false, inArena = false;
    bool inQueue = false, usingLfg = false, freeQueue = true, accessByLevel = true;
    bool invited = false, acceptedBg = false, rejectBgJoin = false;
    bool canLeaveStartingArea = true;
    uint32 level = 20;
    uint32 queueSlot = 0;
    BattlegroundQueueTypeId bgQueueType = BATTLEGROUND_QUEUE_NONE;
    Roles role = ROLES_DPS;
    std::set<uint32> auras;
    Map map;

    Guid GetGUID() const { return guid; }
    WorldSession* GetSession() { return hasSession ? session : nullptr; }
    bool IsInWorld() const { return inWorld; }
    bool IsDuringRemoveFromWorld() const { return removing; }
    bool IsAlive() const { return alive; }
    bool IsInCombat() const { return combat; }
    bool IsBeingTeleported() const { return teleport; }
    bool IsInFlight() const { return inFlight; }
    void* GetTransport() const { return nullptr; }
    void* GetVehicle() const { return nullptr; }
    bool InBattleground() const { return inBg; }
    bool InArena() const { return inArena; }
    bool InBattlegroundQueue() const { return inQueue; }
    bool InBattlegroundQueueForBattlegroundQueueType(BattlegroundQueueTypeId type) const
    {
        return inQueue && bgQueueType == type;
    }
    bool IsInvitedForBattlegroundQueueType(BattlegroundQueueTypeId type) const
    {
        return invited && bgQueueType == type;
    }
    uint32 GetBattlegroundQueueIndex(BattlegroundQueueTypeId type) const
    {
        return inQueue && bgQueueType == type ? queueSlot : PLAYER_MAX_BATTLEGROUND_QUEUES;
    }
    Map* GetMap() { return &map; }
    void* GetGroup() const { return nullptr; }
    bool IsUsingLfg() const { return usingLfg; }
    uint32 GetLevel() const { return level; }
    bool GetBGAccessByLevel(BattlegroundTypeId) const { return accessByLevel; }
    bool HasAura(uint32 spell) const { return auras.count(spell) != 0; }
    bool HasFreeBattlegroundQueueId() const { return freeQueue; }
    Roles GetRoleForGroup() const { return role; }
};

class WorldSession
{
public:
    Player* owner = nullptr;
    uint32 bgJoinCalls = 0, bgPortCalls = 0;
    uint32 lastJoinType = 0, lastSlot = 0, lastAction = 0;
    bool lastAsGroup = true, lastHasRole = true;
    uint8 lastRoleMask = 0xff;

    void HandleBattlemasterJoinOpcode(WorldPackets::Battleground::BattlemasterJoin& packet)
    {
        ++bgJoinCalls;
        lastJoinType = packet.Guid.GetCounter();
        lastAsGroup = packet.AsGroup;
        lastHasRole = packet.HasRoleMask;
        lastRoleMask = packet.RoleMask;
        if (!owner || owner->rejectBgJoin)
            return;
        if (packet.Guid.GetCounter() != BATTLEGROUND_RB || packet.AsGroup)
            return;
        owner->inQueue = true;
        owner->bgQueueType = BATTLEGROUND_QUEUE_RB;
        owner->queueSlot = 0;
        owner->invited = false;
        owner->freeQueue = false;
    }
    void HandleBattleFieldPortOpcode(WorldPackets::Battleground::BattlefieldPort& packet)
    {
        ++bgPortCalls;
        lastAction = packet.Action;
        lastSlot = packet.QueueSlot;
        if (!owner)
            return;
        assert(packet.Guid.GetCounter() == 0);
        if (packet.Action == 1 && owner->invited)
        {
            owner->inQueue = false;
            owner->invited = false;
            owner->acceptedBg = true;
            owner->teleport = true;
        }
        else if (packet.Action == 0)
        {
            owner->inQueue = false;
            owner->invited = false;
        }
    }
};

struct Battleground { };

struct BattlegroundMgr
{
    Battleground bgTemplate;
    uint32 removeCalls = 0;
    Player* lastRemoved = nullptr;
    BattlegroundQueueTypeId lastRemoveType = BATTLEGROUND_QUEUE_NONE;

    static BattlegroundQueueTypeId BGQueueTypeId(BattlegroundTypeId type, uint8)
    {
        return type == BATTLEGROUND_RB ? BATTLEGROUND_QUEUE_RB : BATTLEGROUND_QUEUE_NONE;
    }
    Battleground* GetBattlegroundTemplate(BattlegroundTypeId) { return &bgTemplate; }
    void RemovePlayerFromQueue(Player* player, BattlegroundQueueTypeId type)
    {
        ++removeCalls;
        lastRemoved = player;
        lastRemoveType = type;
        if (player)
        {
            player->inQueue = false;
            player->invited = false;
            player->bgQueueType = BATTLEGROUND_QUEUE_NONE;
        }
    }
};
BattlegroundMgr bgMgr;
BattlegroundMgr* sBattlegroundMgr = &bgMgr;

struct LFGDungeonStore
{
    uint32 GetNumRows() const { return 100; }
};
LFGDungeonStore sLFGDungeonStore;

struct LFGMgr
{
    bool optionEnabled = true;
    bool rejectJoin = false;
    bool completeOnAccept = false;
    uint32 activeQueueId = 0;
    uint32 proposalId = 0;
    uint32 nextQueueId = 1;
    Player* boundPlayer = nullptr;
    lfg::LfgRoles joinedRole = lfg::PLAYER_ROLE_NONE;
    lfg::LfgDungeonSet joinedDungeons;
    std::string joinedComment;
    uint32 joinCalls = 0, updateCalls = 0, acceptCalls = 0, declineCalls = 0, leaveCalls = 0;
    std::map<uint32, lfg::LFGDungeonData> dungeons;
    lfg::PlayerQueueDataMap queues;

    bool isOptionEnabled(uint32 option)
    {
        return optionEnabled && (option & lfg::LFG_OPTION_ENABLE_DUNGEON_FINDER);
    }
    lfg::LFGDungeonData const* GetLFGDungeon(uint32 id) const
    {
        auto it = dungeons.find(id);
        return it == dungeons.end() ? nullptr : &it->second;
    }
    lfg::PlayerQueueDataMap const* GetPlayerQueues(Guid) const
    {
        return queues.empty() ? nullptr : &queues;
    }
    lfg::LfgState GetActiveState(Guid) const
    {
        if (!activeQueueId)
            return lfg::LFG_STATE_NONE;
        auto it = queues.find(activeQueueId);
        return it == queues.end() ? lfg::LFG_STATE_NONE : it->second.State;
    }
    uint32 GetActiveQueueId(Guid) const { return activeQueueId; }
    uint32 GetProposalId(Guid) const { return proposalId; }
    void JoinLfg(Player* player, lfg::LfgRoles role, lfg::LfgDungeonSet& dungeonsSet,
        std::string const& comment)
    {
        ++joinCalls;
        joinedRole = role;
        joinedDungeons = dungeonsSet;
        joinedComment = comment;
        boundPlayer = player;
        if (rejectJoin)
            return;
        queues.clear();
        activeQueueId = nextQueueId++;
        lfg::PlayerQueueData data;
        data.State = lfg::LFG_STATE_QUEUED;
        queues[activeQueueId] = data;
        if (player)
            player->usingLfg = true;
    }
    void UpdateProposal(uint32 id, Guid, bool accept)
    {
        ++updateCalls;
        if (accept)
            ++acceptCalls;
        else
            ++declineCalls;
        if (!accept)
        {
            if (proposalId == id)
            {
                proposalId = 0;
                if (auto it = queues.find(activeQueueId); it != queues.end())
                    it->second.State = lfg::LFG_STATE_QUEUED;
            }
            return;
        }
        if (completeOnAccept && proposalId == id)
        {
            proposalId = 0;
            if (auto it = queues.find(activeQueueId); it != queues.end())
                it->second.State = lfg::LFG_STATE_DUNGEON;
            if (boundPlayer)
                boundPlayer->teleport = true;
        }
    }
    void LeaveLfg(Guid, uint32 queueId)
    {
        ++leaveCalls;
        queues.erase(queueId);
        if (activeQueueId == queueId)
            activeQueueId = 0;
        if (proposalId && queues.empty())
            proposalId = 0;
        if (boundPlayer && queues.empty())
            boundPlayer->usingLfg = false;
    }
    void BeginProposal(uint32 id)
    {
        proposalId = id;
        if (auto it = queues.find(activeQueueId); it != queues.end())
            it->second.State = lfg::LFG_STATE_PROPOSAL;
    }
};
LFGMgr lfgMgr;
LFGMgr* sLFGMgr = &lfgMgr;

bool CanPlayerLeaveStartingArea(Player const* player)
{
    return player && player->canLeaveStartingArea;
}

struct PlayerbotAI
{
    Player* bot = nullptr;
    Player* GetBot() const { return bot; }
    bool IsRealPlayer() const { return false; }
    bool HasRealPlayerMaster() const { return false; }
};
'''

tests = r'''
using namespace BotLife;

struct Fixture
{
    Player bot;
    WorldSession session;
    PlayerbotAI ai{ &bot };
    Fixture()
    {
        bot.session = &session;
        session.owner = &bot;
        queueSettings = {};
        bgMgr = BattlegroundMgr{};
        sBattlegroundMgr = &bgMgr;
        lfgMgr = LFGMgr{};
        sLFGMgr = &lfgMgr;
        lfgMgr.dungeons = {
            { 2, { 2, 15, 80, lfg::LFG_TYPE_RANDOM, lfg::LFG_CATEGORY_DUNGEON, false } },
            { 10, { 10, 15, 25, lfg::LFG_TYPE_DUNGEON, lfg::LFG_CATEGORY_DUNGEON, false } },
            { 11, { 11, 20, 30, lfg::LFG_TYPE_DUNGEON, lfg::LFG_CATEGORY_DUNGEON, false } },
            { 12, { 12, 15, 25, lfg::LFG_TYPE_DUNGEON, lfg::LFG_CATEGORY_DUNGEON, true } },
            { 13, { 13, 20, 30, lfg::LFG_TYPE_RAID, lfg::LFG_CATEGORY_DUNGEON, false } },
            { 14, { 14, 20, 30, lfg::LFG_TYPE_DUNGEON, lfg::LFG_CATEGORY_SCENARIO, false } },
            { 15, { 15, 90, 90, lfg::LFG_TYPE_DUNGEON, lfg::LFG_CATEGORY_DUNGEON, false } },
        };
    }
};

int main()
{
    assert(IsGroupQueueActivity(ActivityType::Battleground));
    assert(IsGroupQueueActivity(ActivityType::Dungeon));
    assert(!IsGroupQueueActivity(ActivityType::Leisure));
    assert(CreateGroupQueueExecutor(ActivityType::Leisure, 1000) == nullptr);

    // Disabled defaults never touch battleground or LFG queues.
    {
        Fixture f;
        auto bg = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        bg->Start(f.ai);
        assert(bg->Update(f.ai, 1) == ActivityResult::Failed);
        assert(f.session.bgJoinCalls == 0);
        auto dungeon = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        dungeon->Start(f.ai);
        assert(dungeon->Update(f.ai, 1) == ActivityResult::Failed);
        assert(lfgMgr.joinCalls == 0);
    }

    // Native Battleground join packet layout, invite acceptance, entry and timeout.
    {
        Fixture f;
        queueSettings.battlegroundEnabled = true;
        auto bg = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        bg->Start(f.ai);
        assert(bg->GetType() == ActivityType::Battleground);
        assert(f.session.bgJoinCalls == 1);
        assert(f.session.lastJoinType == BATTLEGROUND_RB);
        assert(!f.session.lastAsGroup && !f.session.lastHasRole);
        assert(f.bot.InBattlegroundQueueForBattlegroundQueueType(BATTLEGROUND_QUEUE_RB));
        assert(bg->Update(f.ai, 100) == ActivityResult::Running);
        assert(!bg->AllowsTeleportTransition());
        f.bot.invited = true;
        assert(bg->Update(f.ai, 100) == ActivityResult::Running);
        assert(f.session.bgPortCalls == 1 && f.session.lastAction == 1 && f.session.lastSlot == 0);
        assert(f.bot.acceptedBg && f.bot.teleport);
        assert(bg->AllowsTeleportTransition());
        assert(bg->Update(f.ai, 100) == ActivityResult::Running);
        f.bot.inBg = true;
        assert(bg->Update(f.ai, 100) == ActivityResult::Completed);
        assert(!bg->AllowsTeleportTransition());

        Fixture timeout;
        queueSettings.battlegroundEnabled = true;
        auto queued = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        queued->Start(timeout.ai);
        assert(queued->Update(timeout.ai, 999) == ActivityResult::Running);
        assert(queued->Update(timeout.ai, 1) == ActivityResult::Failed);
        assert(bgMgr.removeCalls == 1 && !timeout.bot.inQueue);

        Fixture cancel;
        queueSettings.battlegroundEnabled = true;
        auto interrupted = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        interrupted->Start(cancel.ai);
        interrupted->Interrupt(cancel.ai, InterruptReason::Reset);
        assert(bgMgr.removeCalls == 1 && !cancel.bot.inQueue);
        assert(!interrupted->AllowsTeleportTransition());

        Fixture handoff;
        queueSettings.battlegroundEnabled = true;
        auto accepted = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        accepted->Start(handoff.ai);
        handoff.bot.invited = true;
        assert(accepted->Update(handoff.ai, 100) == ActivityResult::Running);
        assert(accepted->AllowsTeleportTransition());
        accepted->Interrupt(handoff.ai, InterruptReason::Teleport);
        assert(bgMgr.removeCalls == 0); // Accepted core handoff owns the transfer.

        Fixture external;
        queueSettings.battlegroundEnabled = true;
        auto externalQueue = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        externalQueue->Start(external.ai);
        external.bot.teleport = true;
        externalQueue->Interrupt(external.ai, InterruptReason::Teleport);
        assert(bgMgr.removeCalls == 1 && !external.bot.inQueue);

        Fixture deserter;
        queueSettings.battlegroundEnabled = true;
        deserter.bot.auras.insert(26013);
        auto blocked = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        blocked->Start(deserter.ai);
        assert(blocked->Update(deserter.ai, 1) == ActivityResult::Failed);
        assert(deserter.session.bgJoinCalls == 0);

        Fixture combat;
        queueSettings.battlegroundEnabled = true;
        combat.bot.combat = true;
        auto busy = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        busy->Start(combat.ai);
        assert(busy->Update(combat.ai, 1) == ActivityResult::Failed);
        assert(combat.session.bgJoinCalls == 0);

        Fixture starting;
        queueSettings.battlegroundEnabled = true;
        starting.bot.canLeaveStartingArea = false;
        auto locked = CreateGroupQueueExecutor(ActivityType::Battleground, 1000);
        locked->Start(starting.ai);
        assert(locked->Update(starting.ai, 1) == ActivityResult::Failed);
        assert(starting.session.bgJoinCalls == 0);
    }

    // Native LFG join, bounded dungeon set/role, proposal accept/decline and timeout.
    {
        Fixture f;
        queueSettings.dungeonEnabled = true;
        f.bot.role = ROLES_TANK;
        auto dungeon = CreateGroupQueueExecutor(ActivityType::Dungeon, 2000);
        dungeon->Start(f.ai);
        assert(dungeon->GetType() == ActivityType::Dungeon);
        assert(lfgMgr.joinCalls == 1);
        assert(lfgMgr.joinedRole == lfg::PLAYER_ROLE_TANK);
        assert(lfgMgr.joinedDungeons == lfg::LfgDungeonSet{ 2 });
        assert(lfgMgr.joinedComment == "botlife");
        assert(f.bot.IsUsingLfg());
        assert(dungeon->Update(f.ai, 100) == ActivityResult::Running);
        assert(!dungeon->AllowsTeleportTransition());

        lfgMgr.completeOnAccept = false;
        lfgMgr.BeginProposal(77);
        assert(dungeon->Update(f.ai, 100) == ActivityResult::Running);
        assert(lfgMgr.updateCalls == 1 && lfgMgr.acceptCalls == 1);
        assert(dungeon->AllowsTeleportTransition());
        assert(dungeon->Update(f.ai, 100) == ActivityResult::Running);
        assert(lfgMgr.updateCalls == 1); // One answer per native proposal.
        lfgMgr.proposalId = 0;
        lfgMgr.queues[lfgMgr.activeQueueId].State = lfg::LFG_STATE_QUEUED;
        assert(dungeon->Update(f.ai, 100) == ActivityResult::Running);
        assert(!dungeon->AllowsTeleportTransition());
        lfgMgr.BeginProposal(78);
        f.bot.combat = true;
        assert(dungeon->Update(f.ai, 100) == ActivityResult::Failed);
        assert(lfgMgr.declineCalls == 1 && lfgMgr.leaveCalls >= 1);
        assert(lfgMgr.activeQueueId == 0);

        Fixture accepted;
        queueSettings.dungeonEnabled = true;
        accepted.bot.role = ROLES_HEALER;
        lfgMgr.completeOnAccept = true;
        auto group = CreateGroupQueueExecutor(ActivityType::Dungeon, 2000);
        group->Start(accepted.ai);
        assert(lfgMgr.joinedRole == lfg::PLAYER_ROLE_HEALER);
        lfgMgr.BeginProposal(88);
        assert(group->Update(accepted.ai, 100) == ActivityResult::Running);
        assert(lfgMgr.acceptCalls == 1 && accepted.bot.teleport);
        assert(group->AllowsTeleportTransition());
        accepted.bot.map.instanceable = true;
        assert(group->Update(accepted.ai, 100) == ActivityResult::Completed);
        assert(!group->AllowsTeleportTransition());

        Fixture timeout;
        queueSettings.dungeonEnabled = true;
        auto queued = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        queued->Start(timeout.ai);
        assert(queued->Update(timeout.ai, 999) == ActivityResult::Running);
        assert(queued->Update(timeout.ai, 1) == ActivityResult::Failed);
        assert(lfgMgr.leaveCalls == 1 && lfgMgr.queues.empty());

        Fixture transfer;
        queueSettings.dungeonEnabled = true;
        auto waiting = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        waiting->Start(transfer.ai);
        lfgMgr.queues[lfgMgr.activeQueueId].State = lfg::LFG_STATE_DUNGEON;
        lfgMgr.proposalId = 0;
        assert(waiting->Update(transfer.ai, 999) == ActivityResult::Running);
        assert(waiting->Update(transfer.ai, 1) == ActivityResult::Failed);
        assert(lfgMgr.leaveCalls == 0);

        Fixture rejected;
        queueSettings.dungeonEnabled = true;
        lfgMgr.rejectJoin = true;
        auto declined = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        declined->Start(rejected.ai);
        assert(declined->Update(rejected.ai, 1) == ActivityResult::Failed);
        assert(lfgMgr.joinCalls == 1);

        Fixture specific;
        queueSettings.dungeonEnabled = true;
        lfgMgr.dungeons.erase(2);
        auto near = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        near->Start(specific.ai);
        assert(lfgMgr.joinCalls == 1);
        assert((lfgMgr.joinedDungeons == lfg::LfgDungeonSet{ 11, 10 }));
        assert(!lfgMgr.joinedDungeons.count(12) && !lfgMgr.joinedDungeons.count(13) &&
            !lfgMgr.joinedDungeons.count(14) && !lfgMgr.joinedDungeons.count(15));

        Fixture external;
        queueSettings.dungeonEnabled = true;
        auto externalQueue = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        externalQueue->Start(external.ai);
        external.bot.teleport = true;
        externalQueue->Interrupt(external.ai, InterruptReason::Teleport);
        assert(lfgMgr.leaveCalls == 1 && lfgMgr.queues.empty());

        Fixture deserter;
        queueSettings.dungeonEnabled = true;
        deserter.bot.auras.insert(lfg::LFG_SPELL_DUNGEON_DESERTER);
        auto blocked = CreateGroupQueueExecutor(ActivityType::Dungeon, 1000);
        blocked->Start(deserter.ai);
        assert(blocked->Update(deserter.ai, 1) == ActivityResult::Failed);
        assert(lfgMgr.joinCalls == 0);
    }
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="botlife-queue-") as tmp:
    source = pathlib.Path(tmp) / "queue_regression.cpp"
    binary = pathlib.Path(tmp) / "queue_regression"
    source.write_text(mocks + "\n" + production + "\n" + tests)
    subprocess.run([
        compiler, "-std=c++20", "-Wall", "-Wextra", "-Werror", "-UNDEBUG",
        "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
        str(source), "-o", str(binary)
    ], check=True)
    subprocess.run([str(binary)], check=True, env={
        "ASAN_OPTIONS": "halt_on_error=1:detect_leaks=1",
        "UBSAN_OPTIONS": "halt_on_error=1",
    })
print("BotLife native battleground/LFG queue policy passed")
