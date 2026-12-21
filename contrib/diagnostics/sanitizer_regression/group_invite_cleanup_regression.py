#!/usr/bin/env python3
"""Exercise stale party-invite cleanup added for core Group/GroupHandler.

Compiles the real Group::RemoveInvite, RemoveAllInvites and AddMember prefix
and the real HandleGroupInviteResponseOpcode against small Player/Group/world
doubles. Checks conditional invite ownership, stale leader cleanup and the
uncreated-group accept rejection paths.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]


def function(text, signature):
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


group_cpp = (root / "src/server/game/Groups/Group.cpp").read_text()
handler_cpp = (root / "src/server/game/Handlers/GroupHandler.cpp").read_text()

remove_invite = function(group_cpp, "void Group::RemoveInvite(Player* player)")
remove_all = function(group_cpp, "void Group::RemoveAllInvites()")
add_start = group_cpp.index("bool Group::AddMember(Player* player)")
add_marker = group_cpp.index("    // if the same group invites the player back, cancel the homebind timer", add_start)
add_prefix = group_cpp[add_start:add_marker] + "    return true;\n}\n"
response = function(handler_cpp, "void WorldSession::HandleGroupInviteResponseOpcode(WorldPackets::Party::GroupInviteResponse& packet)")
invite_opcode = function(handler_cpp, "void WorldSession::HandleGroupInviteOpcode(WorldPackets::Party::PartyInviteClient& packet)")

assert "group->RemoveAllInvites();" in invite_opcode
assert "delete group;" in invite_opcode

prefix = r'''
#include <cassert>
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>
using uint8 = std::uint8_t;
using uint32 = std::uint32_t;
using int8 = std::int8_t;

#define TC_LOG_DEBUG(...) ((void)0)
#define TC_LOG_ERROR(...) ((void)0)
#define ASSERT(x) assert(x)

constexpr int MAX_RAID_SUBGROUPS = 8, MAXGROUPSIZE = 5;
constexpr int SMSG_GROUP_DECLINE = 1;
enum PartyOperation { PARTY_OP_INVITE = 1 };
enum PartyResult { ERR_GROUP_FULL = 1, ERR_ALREADY_IN_GROUP_S = 2 };
enum class GroupSlot : uint8 { Original, Instance, Max };

struct ObjectGuid {
    uint32 value = 0;
    bool operator==(ObjectGuid const& other) const { return value == other.value; }
    uint32 GetCounter() const { return value; }
};
struct WorldPacket {
    explicit WorldPacket(int, std::size_t = 0) {}
    WorldPacket& operator<<(std::string const&) { return *this; }
};
struct Player;
struct Group;
struct WorldSession;
namespace WorldPackets { namespace Party { struct GroupInviteResponse { bool Accept = true; }; } }

struct MemberSlot {
    ObjectGuid guid;
    std::string name;
    uint8 group = 0, flags = 0, roles = 0;
};

inline int liveGroups = 0;
inline int deletedGroups = 0;
inline bool lastDeletedInvitesEmpty = false;

struct Group {
    using InvitesList = std::set<Player*>;
    InvitesList m_invitees;
    std::vector<MemberSlot> m_memberSlots;
    uint8* m_subGroupsCounts = nullptr;
    GroupSlot m_slot = GroupSlot::Original;
    ObjectGuid leaderGuid;
    bool created = false, full = false;
    int createCalls = 0, broadcastCalls = 0;

    Group() { ++liveGroups; }
    ~Group() { --liveGroups; ++deletedGroups; lastDeletedInvitesEmpty = m_invitees.empty(); }
    bool IsCreated() const { return created; }
    bool IsLeader(ObjectGuid guid) const { return leaderGuid == guid; }
    ObjectGuid GetLeaderGUID() const { return leaderGuid; }
    bool IsFull() const { return full; }
    void RemoveInvite(Player* player);
    void RemoveAllInvites();
    bool AddMember(Player* player);
    void Create(Player* player);
    void BroadcastGroupUpdate() { ++broadcastCalls; }
    void SubGroupCounterIncrease(uint8) {}
};

struct Player {
    ObjectGuid guid;
    std::string name;
    Group* invite = nullptr;
    Group* groups[2] = {};
    WorldSession* session = nullptr;
    int uninviteCalls = 0;

    ObjectGuid GetGUID() const { return guid; }
    std::string const& GetName() const { return name; }
    Group* GetGroupInvite() const { return invite; }
    void SetGroupInvite(Group* group) { invite = group; }
    Group* GetGroup(GroupSlot slot) const { return groups[static_cast<uint32>(slot)]; }
    void SetGroup(GroupSlot slot, Group* group, int8) { groups[static_cast<uint32>(slot)] = group; }
    WorldSession* GetSession() const { return session; }
    void UninviteFromGroup();
};

inline std::map<uint32, Player*> onlinePlayers;

struct ObjectAccessor {
    static Player* FindPlayer(ObjectGuid guid) {
        auto itr = onlinePlayers.find(guid.value);
        return itr == onlinePlayers.end() ? nullptr : itr->second;
    }
};

struct WorldSession {
    Player* _player = nullptr;
    int partyResults = 0;
    PartyResult lastResult = ERR_GROUP_FULL;
    std::string lastMember;

    Player* GetPlayer() const { return _player; }
    void SendPartyResult(PartyOperation, std::string const& member, PartyResult result) {
        ++partyResults;
        lastMember = member;
        lastResult = result;
    }
    void SendPacket(WorldPacket*) {}
    std::string GetPlayerInfo() const { return "test-player"; }
    void HandleGroupInviteResponseOpcode(WorldPackets::Party::GroupInviteResponse& packet);
};

inline Player* ObjectAccessorFindHack = nullptr;

inline void Group::Create(Player* player)
{
    created = true;
    ++createCalls;
    leaderGuid = player->guid;
}

inline void Player::UninviteFromGroup()
{
    ++uninviteCalls;
    if (Group* group = GetGroupInvite())
        group->RemoveInvite(this);
}
'''

suffix = r'''
static Player MakePlayer(WorldSession& session, uint32 id, char const* name)
{
    Player player;
    player.guid.value = id;
    player.name = name;
    player.session = &session;
    return player;
}

static void ResetCounters()
{
    liveGroups = 0;
    deletedGroups = 0;
    lastDeletedInvitesEmpty = false;
    onlinePlayers.clear();
}

static void TestInviteOwnership()
{
    ResetCounters();
    WorldSession session;
    Player player = MakePlayer(session, 1, "P");
    Group current, other;
    player.SetGroupInvite(&other);
    current.m_invitees.insert(&player);
    current.RemoveInvite(&player);
    assert(player.GetGroupInvite() == &other);
    assert(current.m_invitees.empty());

    player.SetGroupInvite(&current);
    current.m_invitees.insert(&player);
    current.RemoveInvite(&player);
    assert(player.GetGroupInvite() == nullptr);

    Player first = MakePlayer(session, 2, "A"), second = MakePlayer(session, 3, "B");
    current.m_invitees.insert(&first);
    current.m_invitees.insert(&second);
    first.SetGroupInvite(&current);
    second.SetGroupInvite(&other);
    current.RemoveAllInvites();
    assert(first.GetGroupInvite() == nullptr);
    assert(second.GetGroupInvite() == &other);
    assert(current.m_invitees.empty());
}

static void TestAddMemberInvites()
{
    ResetCounters();
    WorldSession session;
    Player player = MakePlayer(session, 1, "P");
    Group target;
    Group existing;
    player.SetGroup(GroupSlot::Original, &existing, 0);

    // Member already in a group of this slot must not be inserted or lose a pending invite.
    Group pending;
    player.SetGroupInvite(&pending);
    target.m_slot = GroupSlot::Original;
    assert(!target.AddMember(&player));
    assert(target.m_memberSlots.empty());
    assert(player.GetGroupInvite() == &pending);

    // A stale uncreated group led by the joining player is released.
    player.SetGroup(GroupSlot::Original, nullptr, 0);
    Group staleLeader;
    staleLeader.created = false;
    staleLeader.leaderGuid = player.guid;
    staleLeader.m_invitees.insert(&player);
    player.SetGroupInvite(&staleLeader);
    target.m_slot = GroupSlot::Original;
    assert(target.AddMember(&player));
    assert(player.uninviteCalls == 1);
    assert(player.GetGroupInvite() == nullptr);
    assert(staleLeader.m_invitees.empty());
    assert(player.GetGroup(GroupSlot::Original) == &target);
    assert(target.m_memberSlots.size() == 1);

    // A stale invite from someone else's uncreated group is removed.
    Player otherPlayer = MakePlayer(session, 2, "Other");
    player.SetGroup(GroupSlot::Original, nullptr, 0);
    Group staleOther;
    staleOther.leaderGuid = otherPlayer.guid;
    staleOther.m_invitees.insert(&player);
    player.SetGroupInvite(&staleOther);
    Group target2;
    target2.m_slot = GroupSlot::Original;
    assert(target2.AddMember(&player));
    assert(staleOther.m_invitees.empty());
    assert(player.GetGroupInvite() == nullptr);
    assert(player.GetGroup(GroupSlot::Original) == &target2);

    // Joining an instance/LFG group must keep a pending home-party invite.
    Group homePending;
    Group instanceTarget;
    instanceTarget.m_slot = GroupSlot::Instance;
    player.SetGroup(GroupSlot::Original, nullptr, 0);
    player.SetGroup(GroupSlot::Instance, nullptr, 0);
    homePending.m_invitees.insert(&player);
    player.SetGroupInvite(&homePending);
    assert(instanceTarget.AddMember(&player));
    assert(player.GetGroup(GroupSlot::Instance) == &instanceTarget);
    assert(player.GetGroupInvite() == &homePending);
    assert(homePending.m_invitees.count(&player) == 1);
}

static void TestInviteResponseStaleCases()
{
    ResetCounters();
    WorldSession session;
    Player invitee = MakePlayer(session, 1, "Invitee");
    session._player = &invitee;
    WorldPackets::Party::GroupInviteResponse accept;
    accept.Accept = true;

    // Uncreated group with offline leader is removed, including pending invites.
    {
        Player leader = MakePlayer(session, 2, "Leader");
        Group* group = new Group;
        group->leaderGuid = leader.guid;
        group->m_invitees.insert(&leader);
        group->m_invitees.insert(&invitee);
        leader.SetGroupInvite(group);
        invitee.SetGroupInvite(group);
        onlinePlayers.clear();
        int before = liveGroups;
        session.HandleGroupInviteResponseOpcode(accept);
        assert(deletedGroups == 1 && lastDeletedInvitesEmpty);
        assert(liveGroups == before - 1);
    }

    // Leader has joined a home group: stale uncreated invite is discarded.
    {
        ResetCounters();
        Player leader = MakePlayer(session, 2, "Leader");
        Group home;
        leader.SetGroup(GroupSlot::Original, &home, 0);
        Group* group = new Group;
        group->leaderGuid = leader.guid;
        group->m_invitees.insert(&leader);
        group->m_invitees.insert(&invitee);
        leader.SetGroupInvite(group);
        invitee.SetGroupInvite(group);
        onlinePlayers[leader.guid.value] = &leader;
        int before = liveGroups;
        session.HandleGroupInviteResponseOpcode(accept);
        assert(deletedGroups == 1 && lastDeletedInvitesEmpty);
        assert(liveGroups == before - 1);
        assert(invitee.GetGroupInvite() == nullptr);
    }

    // Leader's invite now belongs to another group: stale group is discarded.
    {
        ResetCounters();
        Player leader = MakePlayer(session, 2, "Leader");
        Group otherInvite;
        leader.SetGroupInvite(&otherInvite);
        Group* group = new Group;
        group->leaderGuid = leader.guid;
        group->m_invitees.insert(&leader);
        group->m_invitees.insert(&invitee);
        invitee.SetGroupInvite(group);
        onlinePlayers[leader.guid.value] = &leader;
        int before = liveGroups;
        session.HandleGroupInviteResponseOpcode(accept);
        assert(deletedGroups == 1 && lastDeletedInvitesEmpty);
        assert(liveGroups == before - 1);
        assert(invitee.GetGroupInvite() == nullptr);
    }

    // Invitee already has a home group: reject without creating this group.
    {
        ResetCounters();
        Player leader = MakePlayer(session, 2, "Leader");
        Group homeForInvitee;
        invitee.SetGroup(GroupSlot::Original, &homeForInvitee, 0);
        invitee.SetGroup(GroupSlot::Instance, nullptr, 0);
        Group* group = new Group;
        group->leaderGuid = leader.guid;
        group->m_invitees.insert(&leader);
        group->m_invitees.insert(&invitee);
        leader.SetGroupInvite(group);
        invitee.SetGroupInvite(group);
        onlinePlayers[leader.guid.value] = &leader;
        int before = liveGroups;
        session.partyResults = 0;
        session.HandleGroupInviteResponseOpcode(accept);
        assert(deletedGroups == 0);
        assert(liveGroups == before);
        assert(session.partyResults == 1 && session.lastResult == ERR_ALREADY_IN_GROUP_S);
        assert(!group->created);
        invitee.SetGroup(GroupSlot::Original, nullptr, 0);
        delete group;
    }

    // Normal accept creates the group and adds the invitee.
    {
        ResetCounters();
        Player leader = MakePlayer(session, 2, "Leader");
        Group* group = new Group;
        group->leaderGuid = leader.guid;
        group->m_invitees.insert(&leader);
        group->m_invitees.insert(&invitee);
        leader.SetGroupInvite(group);
        invitee.SetGroupInvite(group);
        invitee.SetGroup(GroupSlot::Original, nullptr, 0);
        onlinePlayers[leader.guid.value] = &leader;
        int before = liveGroups;
        session.HandleGroupInviteResponseOpcode(accept);
        assert(deletedGroups == 0 && liveGroups == before);
        assert(group->created && group->createCalls == 1);
        assert(group->m_memberSlots.size() == 1);
        assert(group->m_memberSlots[0].guid == invitee.guid);
        assert(group->broadcastCalls == 1);
        assert(invitee.GetGroupInvite() == nullptr);
        delete group;
    }
}

int main()
{
    TestInviteOwnership();
    TestAddMemberInvites();
    TestInviteResponseStaleCases();
}
'''

source = prefix + "\n" + remove_invite + "\n" + remove_all + "\n" + add_prefix + "\n" + response + "\n" + suffix
with tempfile.TemporaryDirectory(prefix="loa-group-invite-") as directory:
    cpp = Path(directory) / "regression.cpp"
    exe = Path(directory) / "regression"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", str(cpp), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("PASS: group invite ownership, stale invite cleanup and uncreated-group response checks")
