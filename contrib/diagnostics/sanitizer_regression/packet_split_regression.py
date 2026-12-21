#!/usr/bin/env python3
"""Exercise the packet parsing/handlers introduced by upstream #511.

Compiles the real read functions and affected handlers against a small
scripted WorldPacket double. Verifies field ordering, GUID bit/byte orders,
chat payload layouts, addon-prefix softcap handling, the guild max-XP packet
byte count, and BugTicket lifetime. With --verify-mutations, restores the two
regressions present in the upstream patch and checks that this test fails.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]
verify_mutations = "--verify-mutations" in sys.argv[3:]


def function(text, signature):
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


def enum_block(text, marker):
    start = text.index(marker)
    end = text.index("};", start) + 2
    return text[start:end]


chat_src = (root / "src/server/game/Server/Packets/ChatPackets.cpp").read_text()
misc_src = (root / "src/server/game/Server/Packets/MiscPackets.cpp").read_text()
npc_src = (root / "src/server/game/Server/Packets/NPCPackets.cpp").read_text()
guild_src = (root / "src/server/game/Server/Packets/GuildPackets.cpp").read_text()
ticket_pkt_src = (root / "src/server/game/Server/Packets/TicketPackets.cpp").read_text()
vehicle_src = (root / "src/server/game/Server/Packets/VehiclePackets.cpp").read_text()
session_src = (root / "src/server/game/Server/WorldSession.cpp").read_text()
guild_handler_src = (root / "src/server/game/Handlers/GuildHandler.cpp").read_text()
ticket_handler_src = (root / "src/server/game/Handlers/TicketHandler.cpp").read_text()
defines_src = (root / "src/server/game/Miscellaneous/SharedDefines.h").read_text()
opcodes_src = (root / "src/server/game/Server/Protocol/Opcodes.h").read_text()

chat_opcodes = sorted(set(
    re.findall(r"^\s*(CMSG_MESSAGECHAT_[A-Z_]+)\s*=\s*(0x[0-9A-Fa-f]+),", opcodes_src, re.M)
))
assert ("CMSG_MESSAGECHAT_SAY", "0x0A9A") in chat_opcodes
opcode_enum = "enum OpcodeClient : uint16 { " + ", ".join(
    f"{name} = {value}" for name, value in chat_opcodes
) + ", CMSG_UNKNOWN_TEST = 0x1FFF };"

chat_msg_enum = enum_block(defines_src, "enum ChatMsg : uint8")
language_enum = enum_block(defines_src, "enum Language\n")

ops = []
ops.append(function(chat_src, "ChatMsg WorldPackets::Chat::ChatMessage::OpcToChatMsg(OpcodeClient opcode)"))
ops.append(function(chat_src, "void WorldPackets::Chat::ChatMessage::Read()"))
ops.append(function(misc_src, "void WorldPackets::Misc::AddonRegisteredPrefixes::Read()"))
ops.append(function(npc_src, "void WorldPackets::NPC::GossipSelectOption::Read()"))
ops.append(function(guild_src, "void WorldPackets::Guild::SaveGuildEmblem::Read()"))
ops.append(function(ticket_pkt_src, "void WorldPackets::Ticket::SubmitBug::Read()"))
ops.append(function(vehicle_src, "void WorldPackets::Vehicle::RequestVehicleSwitchSeat::Read()"))
ops.append(function(vehicle_src, "void WorldPackets::Vehicle::ChangeSeatsOnControlledVehicle::Read()"))
ops.append(function(session_src, "void WorldSession::HandleAddonRegisteredPrefixesOpcode(WorldPackets::Misc::AddonRegisteredPrefixes& packet)"))
ops.append(function(guild_handler_src, "void WorldSession::HandleGuildRequestMaxDailyXP(WorldPacket& recvPacket)"))
ops.append(function(ticket_handler_src, "void WorldSession::HandleSubmitBugOpcode(WorldPackets::Ticket::SubmitBug& packet)"))

# Guard the non-C++ invariant that the accessory movement sequence starts with
# the extra int8 seat id and ends with the last GUID byte.
vehicle_read = ops[7]
assert "MSEExtraInt8" in vehicle_read and "MSEGuidByte0" in vehicle_read
assert vehicle_read.index("MSEExtraInt8") < vehicle_read.index("MSEGuidByte0")
assert vehicle_read.count("MSE") >= 17

prefix = r'''
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <deque>
#include <string>
#include <vector>
#include <utility>
using uint8 = std::uint8_t;
using uint16 = std::uint16_t;
using uint32 = std::uint32_t;
using uint64 = std::uint64_t;
using int8 = std::int8_t;

#define TC_LOG_DEBUG(...) ((void)0)
#define REGISTERED_ADDON_PREFIX_SOFTCAP 64
constexpr uint16 SMSG_GUILD_MAX_DAILY_XP = 0x1234;
constexpr int LANG_TICKET_REQ = 1;

enum Config { CONFIG_GUILD_DAILY_XP_CAP, CONFIG_TICKET_LEVEL_REQ };

struct ObjectGuid
{
    uint8 bytes[8] = {};
    uint8& operator[](std::size_t i) { return bytes[i]; }
    uint8 const& operator[](std::size_t i) const { return bytes[i]; }
    bool operator==(ObjectGuid const& o) const { return std::memcmp(bytes, o.bytes, 8) == 0; }
};

struct WorldPacket
{
    enum class Kind { Bit, Bits, ByteSeq, String, RawString, U32, Float, I8 };
    struct Op
    {
        Kind kind;
        unsigned arg = 0;
        uint64 number = 0;
        float real = 0.0f;
        std::string text;
    };

    uint16 opcode = 0;
    std::vector<uint64> fields;
    std::deque<Op> queue;
    bool finished = false;

    WorldPacket() = default;
    WorldPacket(uint16 op, std::size_t = 0) : opcode(op) { }

    void Expect(Kind kind, unsigned arg = 0)
    {
        if (queue.empty() || queue.front().kind != kind ||
            ((kind == Kind::Bits || kind == Kind::String) && queue.front().arg != arg))
        {
            std::fprintf(stderr, "expect kind=%d arg=%u; queue empty=%d", static_cast<int>(kind), arg, queue.empty());
            if (!queue.empty())
                std::fprintf(stderr, " front kind=%d arg=%u", static_cast<int>(queue.front().kind), queue.front().arg);
            std::fprintf(stderr, "\n");
            std::abort();
        }
    }

    bool ReadBit()
    {
        Expect(Kind::Bit);
        bool value = queue.front().number != 0;
        queue.pop_front();
        return value;
    }

    uint32 ReadBits(unsigned bits)
    {
        Expect(Kind::Bits, bits);
        uint32 value = static_cast<uint32>(queue.front().number);
        queue.pop_front();
        return value;
    }

    void ReadByteSeq(uint8& out)
    {
        Expect(Kind::ByteSeq);
        out = static_cast<uint8>(queue.front().number);
        queue.pop_front();
    }

    std::string ReadString(unsigned length)
    {
        Expect(Kind::String, length);
        std::string value = std::move(queue.front().text);
        queue.pop_front();
        return value;
    }

    void rfinish() { finished = true; queue.clear(); }

    WorldPacket& operator>>(uint32& out)
    {
        Expect(Kind::U32);
        out = static_cast<uint32>(queue.front().number);
        queue.pop_front();
        return *this;
    }

    WorldPacket& operator>>(float& out)
    {
        Expect(Kind::Float);
        out = queue.front().real;
        queue.pop_front();
        return *this;
    }

    WorldPacket& operator>>(int8& out)
    {
        Expect(Kind::I8);
        out = static_cast<int8>(queue.front().number);
        queue.pop_front();
        return *this;
    }

    WorldPacket& operator>>(std::string& out)
    {
        Expect(Kind::RawString);
        out = std::move(queue.front().text);
        queue.pop_front();
        return *this;
    }

    WorldPacket& operator<<(uint64 value)
    {
        fields.push_back(value);
        return *this;
    }

    void Bit(uint32 value = 0) { queue.push_back({Kind::Bit, 0, value, 0.0f, {}}); }
    void Bits(unsigned bits, uint32 value) { queue.push_back({Kind::Bits, bits, value, 0.0f, {}}); }
    void Byte(uint8 value) { queue.push_back({Kind::ByteSeq, 0, value, 0.0f, {}}); }
    void String(unsigned length, std::string value)
    {
        queue.push_back({Kind::String, length, 0, 0.0f, std::move(value)});
    }
    void Raw(std::string value) { queue.push_back({Kind::RawString, 0, 0, 0.0f, std::move(value)}); }
    void U32(uint32 value) { queue.push_back({Kind::U32, 0, value, 0.0f, {}}); }
    void Float(float value) { queue.push_back({Kind::Float, 0, 0, value, {}}); }
    void I8(int8 value) { queue.push_back({Kind::I8, 0, static_cast<uint8>(value), 0.0f, {}}); }
};

enum MovementStatusElements
{
    MSEExtraInt8,
    MSEHasGuidByte0, MSEHasGuidByte1, MSEHasGuidByte2, MSEHasGuidByte3,
    MSEHasGuidByte4, MSEHasGuidByte5, MSEHasGuidByte6, MSEHasGuidByte7,
    MSEGuidByte0, MSEGuidByte1, MSEGuidByte2, MSEGuidByte3,
    MSEGuidByte4, MSEGuidByte5, MSEGuidByte6, MSEGuidByte7,
    MSEEnd
};

namespace Movement
{
struct ExtraMovementStatusElement
{
    struct DataType
    {
        ObjectGuid guid;
        int8 byteData = 0;
    } Data;

    explicit ExtraMovementStatusElement(MovementStatusElements const* elements) : elements(elements) { }
    MovementStatusElements const* elements;
};
}
'''

opcode_and_enums = opcode_enum + "\n" + chat_msg_enum + "\n" + language_enum + "\n"

stubs_and_decls = r'''
namespace WorldPackets
{
namespace Chat
{
struct ChatMessage
{
    ChatMsg SlashCmd = CHAT_MSG_SAY;
    ::Language Language = LANG_UNIVERSAL;
    std::string Text;
    std::string Target;
    WorldPacket _worldPacket;
    static ChatMsg OpcToChatMsg(OpcodeClient opcode);
    void Read();
};
}

namespace Misc
{
struct AddonRegisteredPrefixes
{
    uint32 Count = 0;
    std::vector<std::string> Prefixes;
    WorldPacket _worldPacket;
    void Read();
};
}

namespace NPC
{
struct GossipSelectOption
{
    uint32 GossipIndex = 0;
    uint32 GossipID = 0;
    ObjectGuid GossipUnit;
    std::string PromotionCode;
    WorldPacket _worldPacket;
    void Read();
};
}

namespace Guild
{
struct SaveGuildEmblem
{
    ObjectGuid Vendor;
    uint32 BStyle = 0;
    uint32 EStyle = 0;
    uint32 BColor = 0;
    uint32 EColor = 0;
    uint32 Bg = 0;
    WorldPacket _worldPacket;
    void Read();
};
}

namespace Ticket
{
struct SubmitBug
{
    float X = 0.0f;
    float Y = 0.0f;
    float Z = 0.0f;
    float Orientation = 0.0f;
    uint32 MapId = 0;
    std::string Note;
    WorldPacket _worldPacket;
    void Read();
};
}

namespace Movement
{
struct MovementInfo { };
bool ReadMovementInfo(WorldPacket&, MovementInfo&, ::Movement::ExtraMovementStatusElement*);
}

namespace Vehicle
{
struct RequestVehicleSwitchSeat
{
    int8 SeatId = 0;
    ObjectGuid VehicleGuid;
    WorldPacket _worldPacket;
    void Read();
};

struct ChangeSeatsOnControlledVehicle
{
    Movement::MovementInfo MovementInfo;
    ObjectGuid AccessoryGuid;
    int8 SeatId = 0;
    WorldPacket _worldPacket;
    void Read();
};
}
}


namespace WorldPackets::Movement
{
inline bool ReadMovementInfo(WorldPacket&, MovementInfo&, ::Movement::ExtraMovementStatusElement* extra)
{
    assert(extra);
    assert(extra->elements[0] == MSEExtraInt8);
    extra->Data.guid[0] = 0xA1;
    extra->Data.guid[7] = 0xB7;
    extra->Data.byteData = -3;
    return true;
}
}

struct Guild
{
    bool IsMember(ObjectGuid const&) const { return true; }
};

struct GuildMgr
{
    Guild guild;
    ObjectGuid lastGuid;
    Guild* GetGuildByGuid(ObjectGuid const& guid) { lastGuid = guid; return &guild; }
};

struct World
{
    uint32 guildCap = 123456;
    uint32 ticketLevelReq = 10;
    uint32 getIntConfig(Config c) const { return c == CONFIG_GUILD_DAILY_XP_CAP ? guildCap : ticketLevelReq; }
};

struct Player
{
    ObjectGuid guid;
    uint32 level = 80;
    ObjectGuid GetGUID() const { return guid; }
    uint32 GetLevel() const { return level; }
};

struct BugTicket
{
    Player* player;
    float x, y, z, orientation;
    uint32 mapId;
    std::string note;
    bool destroyed = false;

    BugTicket(Player* p, float px, float py, float pz, uint32 map, std::string const& n, float o)
        : player(p), x(px), y(py), z(pz), orientation(o), mapId(map), note(n) { }
    ~BugTicket() { destroyed = true; }
};

struct TicketMgr
{
    bool feedback = true;
    std::vector<BugTicket*> tickets;
    bool GetFeedBackSystemStatus() const { return feedback; }
    void AddTicket(BugTicket* ticket) { tickets.push_back(ticket); }
};

struct WorldSession
{
    Player* _player = nullptr;
    std::vector<std::string> _registeredAddonPrefixes;
    bool _filterAddonMessages = true;
    uint16 lastOutOpcode = 0;
    uint64 lastOutValue = 0;
    unsigned sentPackets = 0;
    unsigned notifications = 0;

    Player* GetPlayer() const { return _player; }
    void SendPacket(WorldPacket* packet)
    {
        ++sentPackets;
        lastOutOpcode = packet->opcode;
        assert(!packet->fields.empty());
        lastOutValue = packet->fields.back();
    }
    template <class... Args> void SendNotification(Args&&...) { ++notifications; }

    void HandleAddonRegisteredPrefixesOpcode(WorldPackets::Misc::AddonRegisteredPrefixes& packet);
    void HandleGuildRequestMaxDailyXP(WorldPacket& recvPacket);
    void HandleSubmitBugOpcode(WorldPackets::Ticket::SubmitBug& packet);
};

inline char const* GetTrinityString(int) { return "ticket requirement"; }

World guildWorld;
World* sWorld = &guildWorld;
GuildMgr guildMgr;
GuildMgr* sGuildMgr = &guildMgr;
TicketMgr ticketMgr;
TicketMgr* sTicketMgr = &ticketMgr;
'''

main = r'''
static void TestChatMapping()
{
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_SAY) == CHAT_MSG_SAY);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_YELL) == CHAT_MSG_YELL);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_PARTY) == CHAT_MSG_PARTY);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_RAID) == CHAT_MSG_RAID);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_RAID_WARNING) == CHAT_MSG_RAID_WARNING);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_GUILD) == CHAT_MSG_GUILD);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_OFFICER) == CHAT_MSG_OFFICER);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_WHISPER) == CHAT_MSG_WHISPER);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_EMOTE) == CHAT_MSG_EMOTE);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_CHANNEL) == CHAT_MSG_CHANNEL);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_AFK) == CHAT_MSG_AFK);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_DND) == CHAT_MSG_DND);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_INSTANCE) == CHAT_MSG_INSTANCE_CHAT);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_ADDON_GUILD) == CHAT_MSG_ADDON);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_MESSAGECHAT_ADDON_WHISPER) == CHAT_MSG_ADDON);
    assert(WorldPackets::Chat::ChatMessage::OpcToChatMsg(CMSG_UNKNOWN_TEST) == CHAT_MSG_SAY);
}

static void TestChatRead()
{
    {
        WorldPackets::Chat::ChatMessage msg;
        msg.SlashCmd = CHAT_MSG_SAY;
        msg._worldPacket.U32(LANG_ORCISH);
        msg._worldPacket.Bits(8, 5);
        msg._worldPacket.String(5, "hello");
        msg.Read();
        assert(msg.Language == LANG_ORCISH);
        assert(msg.Text == "hello" && msg.Target.empty());
        assert(msg._worldPacket.queue.empty());
    }
    {
        WorldPackets::Chat::ChatMessage msg;
        msg.SlashCmd = CHAT_MSG_WHISPER;
        msg._worldPacket.U32(LANG_COMMON);
        msg._worldPacket.Bits(8, 4);
        msg._worldPacket.Bits(9, 3);
        msg._worldPacket.String(4, "body");
        msg._worldPacket.String(3, "Bob");
        msg.Read();
        assert(msg.Language == LANG_COMMON);
        assert(msg.Text == "body" && msg.Target == "Bob");
        assert(msg._worldPacket.queue.empty());
    }
    {
        WorldPackets::Chat::ChatMessage msg;
        msg.SlashCmd = CHAT_MSG_CHANNEL;
        msg._worldPacket.U32(LANG_UNIVERSAL);
        msg._worldPacket.Bits(9, 7);
        msg._worldPacket.Bits(8, 5);
        msg._worldPacket.String(5, "hello");
        msg._worldPacket.String(7, "General");
        msg.Read();
        assert(msg.Text == "hello" && msg.Target == "General");
        assert(msg._worldPacket.queue.empty());
    }
    {
        WorldPackets::Chat::ChatMessage msg;
        msg.SlashCmd = CHAT_MSG_EMOTE;
        msg._worldPacket.Bits(8, 4);
        msg._worldPacket.String(4, "wave");
        msg.Read();
        assert(msg.Language == LANG_UNIVERSAL && msg.Text == "wave");
        assert(msg._worldPacket.queue.empty());
    }
    for (ChatMsg cmd : {CHAT_MSG_AFK, CHAT_MSG_DND})
    {
        WorldPackets::Chat::ChatMessage msg;
        msg.SlashCmd = cmd;
        msg._worldPacket.Bits(8, 3);
        msg._worldPacket.String(3, cmd == CHAT_MSG_AFK ? "afk" : "dnd");
        msg.Read();
        assert(msg.Language == LANG_UNIVERSAL);
        assert(msg.Text == (cmd == CHAT_MSG_AFK ? "afk" : "dnd"));
        assert(msg._worldPacket.queue.empty());
    }
    {
        WorldPackets::Chat::ChatMessage msg;
        msg.SlashCmd = CHAT_MSG_GUILD;
        msg._worldPacket.U32(static_cast<uint32>(LANG_ADDON));
        msg._worldPacket.Raw("addon payload");
        msg.Read();
        assert(msg.Language == LANG_ADDON);
        assert(msg.Text == "addon payload" && msg.Target.empty());
        assert(msg._worldPacket.queue.empty());
    }
}

static void TestAddonPrefixes()
{
    WorldPackets::Misc::AddonRegisteredPrefixes packet;
    packet._worldPacket.Bits(24, 2);
    packet._worldPacket.Bits(5, 3);
    packet._worldPacket.Bits(5, 4);
    packet._worldPacket.String(3, "ABC");
    packet._worldPacket.String(4, "TEST");
    packet.Read();
    assert(packet.Count == 2);
    assert(packet.Prefixes == std::vector<std::string>({"ABC", "TEST"}));
    assert(packet._worldPacket.queue.empty() && !packet._worldPacket.finished);

    WorldSession session;
    session.HandleAddonRegisteredPrefixesOpcode(packet);
    assert(session._registeredAddonPrefixes == std::vector<std::string>({"ABC", "TEST"}));
    assert(session._filterAddonMessages);

    WorldPackets::Misc::AddonRegisteredPrefixes overcap;
    overcap._worldPacket.Bits(24, 65);
    overcap.Read();
    assert(overcap.Count == 65 && overcap.Prefixes.empty());
    assert(overcap._worldPacket.finished);
    session._filterAddonMessages = true;
    session._registeredAddonPrefixes.clear();
    session.HandleAddonRegisteredPrefixesOpcode(overcap);
    assert(!session._filterAddonMessages);
    assert(session._registeredAddonPrefixes.empty());
}

static void TestGossipRead()
{
    {
        WorldPackets::NPC::GossipSelectOption packet;
        auto& p = packet._worldPacket;
        p.U32(1); p.U32(2);
        for (int i = 0; i < 7; ++i) p.Bit(0);
        p.Bits(8, 0);
        p.Bit(0); // GossipUnit[2] bit is read after boxTextLength
        // ReadByteSeq order in the packet: 7,3,4,6,0,5, then 2,1
        for (uint8 v : {0x17u, 0x13u, 0x14u, 0x16u, 0x10u, 0x15u, 0x12u, 0x11u})
            p.Byte(v);
        packet.Read();
        assert(packet.GossipIndex == 1 && packet.GossipID == 2);
        assert(packet.PromotionCode.empty());
        for (int i = 0; i < 8; ++i)
            assert(packet.GossipUnit[i] == static_cast<uint8>(0x10 + i));
        assert(p.queue.empty());
    }
    {
        WorldPackets::NPC::GossipSelectOption packet;
        auto& p = packet._worldPacket;
        p.U32(41); p.U32(77);
        for (int i = 0; i < 7; ++i) p.Bit(0);
        p.Bits(8, 6);
        p.Bit(0);
        for (uint8 v : {0x27u, 0x23u, 0x24u, 0x26u, 0x20u, 0x25u})
            p.Byte(v);
        p.String(6, "SECRET");
        p.Byte(0x22u); p.Byte(0x21u);
        packet.Read();
        assert(packet.GossipIndex == 41 && packet.GossipID == 77);
        assert(packet.PromotionCode == "SECRET");
        for (int i = 0; i < 8; ++i)
            assert(packet.GossipUnit[i] == static_cast<uint8>(0x20 + i));
        assert(p.queue.empty());
    }
}

static void TestEmblemRead()
{
    WorldPackets::Guild::SaveGuildEmblem packet;
    auto& p = packet._worldPacket;
    p.U32(11); p.U32(22); p.U32(33); p.U32(44); p.U32(55);
    for (int i = 0; i < 8; ++i) p.Bit(0);
    for (uint8 v : {0x26u, 0x22u, 0x27u, 0x25u, 0x20u, 0x24u, 0x21u, 0x23u})
        p.Byte(v);
    packet.Read();
    assert(packet.BStyle == 11 && packet.Bg == 22 && packet.BColor == 33 &&
           packet.EColor == 44 && packet.EStyle == 55);
    for (int i = 0; i < 8; ++i)
        assert(packet.Vendor[i] == static_cast<uint8>(0x20 + i));
    assert(p.queue.empty());
}

static void TestSubmitBugPacket()
{
    WorldPackets::Ticket::SubmitBug packet;
    auto& p = packet._worldPacket;
    p.Float(1.5f); p.Float(2.5f); p.Float(3.5f); p.Float(4.5f); p.U32(870);
    p.Bits(10, 4); p.String(4, "note");
    packet.Read();
    assert(packet.X == 1.5f && packet.Y == 2.5f && packet.Z == 3.5f);
    assert(packet.Orientation == 4.5f && packet.MapId == 870 && packet.Note == "note");
    assert(p.queue.empty());
}

static void TestVehicleReads()
{
    {
        WorldPackets::Vehicle::RequestVehicleSwitchSeat packet;
        auto& p = packet._worldPacket;
        p.I8(-5);
        for (int i = 0; i < 8; ++i) p.Bit(0);
        // ReadByteSeq order: 5,0,2,3,7,4,6,1
        for (uint8 v : {0x15u, 0x10u, 0x12u, 0x13u, 0x17u, 0x14u, 0x16u, 0x11u})
            p.Byte(v);
        packet.Read();
        assert(packet.SeatId == -5);
        for (int i = 0; i < 8; ++i)
            assert(packet.VehicleGuid[i] == static_cast<uint8>(0x10 + i));
        assert(p.queue.empty());
    }
    {
        WorldPackets::Vehicle::ChangeSeatsOnControlledVehicle packet;
        packet.Read();
        assert(packet.AccessoryGuid[0] == 0xA1 && packet.AccessoryGuid[7] == 0xB7);
        assert(packet.SeatId == -3);
    }
}

static void TestGuildMaxXpHandler()
{
    WorldSession session;
    Player player;
    session._player = &player;
    WorldPacket recv;
    for (int i = 0; i < 8; ++i) recv.Bit(0);
    // Implementation read order: 7,4,3,5,1,2,6,0
    for (uint8 v : {0x17u, 0x14u, 0x13u, 0x15u, 0x11u, 0x12u, 0x16u, 0x10u})
        recv.Byte(v);
    session.HandleGuildRequestMaxDailyXP(recv);
    assert(recv.queue.empty());
    for (int i = 0; i < 8; ++i)
        assert(sGuildMgr->lastGuid[i] == static_cast<uint8>(0x10 + i));
    assert(session.sentPackets == 1);
    assert(session.lastOutOpcode == SMSG_GUILD_MAX_DAILY_XP);
    assert(session.lastOutValue == 123456);
}

static void TestSubmitBugHandler()
{
    WorldSession session;
    Player player;
    session._player = &player;
    WorldPackets::Ticket::SubmitBug packet;
    packet.X = 1.5f; packet.Y = 2.5f; packet.Z = 3.5f;
    packet.Orientation = 4.5f; packet.MapId = 870; packet.Note = "bug note";

    ticketMgr.tickets.clear();
    ticketMgr.feedback = false;
    session.HandleSubmitBugOpcode(packet);
    assert(ticketMgr.tickets.empty());

    ticketMgr.feedback = true;
    player.level = 9;
    session.HandleSubmitBugOpcode(packet);
    assert(ticketMgr.tickets.empty() && session.notifications == 1);

    player.level = 10;
    session.HandleSubmitBugOpcode(packet);
    assert(ticketMgr.tickets.size() == 1);
    BugTicket* ticket = ticketMgr.tickets.back();
    assert(ticket && !ticket->destroyed);
    assert(ticket->player == &player);
    assert(ticket->x == 1.5f && ticket->y == 2.5f && ticket->z == 3.5f);
    assert(ticket->orientation == 4.5f && ticket->mapId == 870 && ticket->note == "bug note");
    delete ticket;
    ticketMgr.tickets.clear();
}

int main()
{
    TestChatMapping();
    TestChatRead();
    TestAddonPrefixes();
    TestGossipRead();
    TestEmblemRead();
    TestSubmitBugPacket();
    TestVehicleReads();
    TestGuildMaxXpHandler();
    TestSubmitBugHandler();
}
'''

base = prefix + opcode_and_enums + stubs_and_decls + "\n".join(ops) + "\n" + main


def compile_and_run(directory, tag, source, expect_success):
    cpp = directory / f"{tag}.cpp"
    binary = directory / tag
    cpp.write_text(source)
    subprocess.run([
        compiler, "-std=c++20", "-O1", "-g", "-fsanitize=address,undefined",
        "-fno-omit-frame-pointer", str(cpp), "-o", str(binary)
    ], check=True)
    result = subprocess.run([str(binary)], capture_output=True, text=True, env=dict(os.environ,
        ASAN_OPTIONS="halt_on_error=1:detect_leaks=1", UBSAN_OPTIONS="halt_on_error=1"))
    if expect_success and result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit(f"{tag} failed")
    if not expect_success and result.returncode == 0:
        raise SystemExit(f"mutation {tag} was not detected")


with tempfile.TemporaryDirectory(prefix="loa-packet-split-") as directory:
    directory = Path(directory)
    compile_and_run(directory, "packet_split", base, True)
    if verify_mutations:
        bad_guild = '''    recvPacket.ReadByteSeq(guid[7]);
    recvPacket.ReadByteSeq(guid[2]);
    recvPacket.ReadByteSeq(guid[6]);
    recvPacket.ReadByteSeq(guid[4]);
    recvPacket.ReadByteSeq(guid[1]);
    recvPacket.ReadByteSeq(guid[5]);
    recvPacket.ReadByteSeq(guid[0]);
    recvPacket.ReadByteSeq(guid[3]);
    recvPacket.ReadByteSeq(guid[5]);
    recvPacket.ReadByteSeq(guid[1]);
    recvPacket.ReadByteSeq(guid[2]);
    recvPacket.ReadByteSeq(guid[6]);
    recvPacket.ReadByteSeq(guid[0]);
'''
        good_guild = '''    recvPacket.ReadByteSeq(guid[7]);
    recvPacket.ReadByteSeq(guid[4]);
    recvPacket.ReadByteSeq(guid[3]);
    recvPacket.ReadByteSeq(guid[5]);
    recvPacket.ReadByteSeq(guid[1]);
    recvPacket.ReadByteSeq(guid[2]);
    recvPacket.ReadByteSeq(guid[6]);
    recvPacket.ReadByteSeq(guid[0]);
'''
        assert good_guild in base
        compile_and_run(directory, "mutation_guild_duplicate_reads",
                        base.replace(good_guild, bad_guild, 1), False)

        good_ticket = '''    if (BugTicket* ticket = new BugTicket(GetPlayer(), packet.X, packet.Y, packet.Z, packet.MapId, packet.Note, packet.Orientation))
        sTicketMgr->AddTicket(ticket);
'''
        bad_ticket = '''    BugTicket ticket(GetPlayer(), packet.X, packet.Y, packet.Z, packet.MapId, packet.Note, packet.Orientation);
    sTicketMgr->AddTicket(&ticket);
'''
        assert good_ticket in base
        compile_and_run(directory, "mutation_ticket_stack_lifetime",
                        base.replace(good_ticket, bad_ticket, 1), False)

print("PASS: packet split parsing, GUID orders, chat layouts, addon softcap, guild read count and ticket lifetime")
