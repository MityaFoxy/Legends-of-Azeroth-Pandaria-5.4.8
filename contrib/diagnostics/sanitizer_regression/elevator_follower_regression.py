#!/usr/bin/env python3
"""Exercise the elevator-follower transition using extracted Transport and Follow code."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = Path(sys.argv[1])
transport_src = (source / 'src/server/game/Entities/Transport/Transport.cpp').read_text()
follow_src = (source / 'src/server/game/Movement/MovementGenerators/FollowMovementGenerator.cpp').read_text()
creature_src = (source / 'src/server/game/Entities/Creature/Creature.cpp').read_text()
assert 'Transport::UpdateFollowerOnElevator(this)' in creature_src.split('void Creature::Update(uint32 diff)', 1)[1].split('switch (m_deathState)', 1)[0]
transport_code = transport_src.split('namespace\n{\n    bool IsElevatorTransport', 1)[1]
transport_code = 'namespace\n{\n    bool IsElevatorTransport' + transport_code
sync_code = follow_src.split('static bool SyncFollowerTransport', 1)[1].split('static void DoMovementInform', 1)[0]
sync_code = 'static bool SyncFollowerTransport' + sync_code
frame_marker = '    Transport* const ownerTransport = owner->GetTransport();'
frame_code = follow_src.split(frame_marker, 1)[1].split('    if (!_lastTargetPosition', 1)[0]
frame_code = frame_marker + frame_code

code = r'''
#include <cassert>
#include <cmath>
#include <map>
#include <set>
#include <string>
#include <vector>
#include <utility>
using uint32 = unsigned; using uint8 = unsigned char; using int32 = int;
enum TypeID { TYPEID_UNIT = 3, TYPEID_PLAYER = 4, TYPEID_GAMEOBJECT = 5 };
enum { GAMEOBJECT_TYPE_TRANSPORT = 11, GAMEOBJECT_TYPE_MO_TRANSPORT = 15 };
enum { CREATURE_FLAG_EXTRA_IGNORE_PATHFINDING = 0x1000, UNIT_STATE_IGNORE_PATHFINDING = 0x80000 };

std::vector<std::string> events;
static void resetEvents() { events.clear(); }
static bool hasEvent(std::string const& e) { for (auto const& x : events) if (x == e) return true; return false; }
static int eventPos(std::string const& e) { for (size_t i = 0; i < events.size(); ++i) if (events[i] == e) return int(i); return -1; }

#define TC_LOG_DEBUG(...) do { } while (0)
struct ObjectGuid {
    bool player = false; int value = 0;
    int GetCounter() const { return value; }
    bool IsPlayer() const { return player; }
    bool IsEmpty() const { return value == 0; }
    bool operator==(ObjectGuid const& o) const { return player == o.player && value == o.value; }
    bool operator!=(ObjectGuid const& o) const { return !(*this == o); }
};
struct Position {
    float x = 0, y = 0, z = 0, o = 0;
    Position() = default;
    Position(float X, float Y, float Z, float O = 0) : x(X), y(Y), z(Z), o(O) {}
    float GetPositionX() const { return x; }
    float GetPositionY() const { return y; }
    float GetPositionZ() const { return z; }
    float GetOrientation() const { return o; }
    void GetPosition(float& X, float& Y, float& Z, float& O) const { X = x; Y = y; Z = z; O = o; }
    void Relocate(float X, float Y, float Z, float O = 0) { x = X; y = Y; z = Z; o = O; }
    Position GetPosition() const { return *this; }
    float GetExactDist2dSq(Position const& p) const { float dx = x - p.x, dy = y - p.y; return dx*dx + dy*dy; }
    float GetExactDist2d(Position const& p) const { return std::sqrt(GetExactDist2dSq(p)); }
    float GetExactDist2d(Position const* p) const { return GetExactDist2d(*p); }
};
struct Map { int id = 1; };
struct WorldSession { bool bot = false; bool IsBot() { return bot; } };

namespace G3D {
struct Vector3 { float x, y, z; Vector3(float X, float Y, float Z) : x(X), y(Y), z(Z) {} };
struct Ray { Vector3 origin, direction; Ray(Vector3 const& o, Vector3 const& d) : origin(o), direction(d) {} };
}
namespace VMAP { enum class ModelIgnoreFlags : uint32 { Nothing = 0 }; }

struct GameObjectTemplate { int type = GAMEOBJECT_TYPE_TRANSPORT; uint32 displayId = 0; };
struct GameObjectDisplayInfoEntry { float minX=0, maxX=0, minY=0, maxY=0, minZ=0, maxZ=0; };
struct DisplayStore {
    GameObjectDisplayInfoEntry entries[64];
    GameObjectDisplayInfoEntry const* LookupEntry(uint32 id) const {
        if (id == 0 || id >= 64) return nullptr;
        return &entries[id];
    }
} sGameObjectDisplayInfoStore;
static void setDisplay(uint32 id, float minX, float maxX, float minY, float maxY, float minZ, float maxZ) {
    sGameObjectDisplayInfoStore.entries[id] = { minX, maxX, minY, maxY, minZ, maxZ };
}

struct Model {
    bool enabled = true;
    bool hits = true;
    float deckZ = 0;
    bool isEnabled() const { return enabled; }
    bool intersectRay(G3D::Ray const& ray, float& maxDist, bool, uint32, VMAP::ModelIgnoreFlags) const {
        float dz = ray.origin.z - deckZ;
        if (!hits || dz < 0.0f || dz > maxDist) return false;
        maxDist = dz;
        return true;
    }
};

struct Transport;
struct WorldObject : Position {
    TypeID typeId = TYPEID_UNIT;
    bool inWorld = true;
    Map* map = nullptr;
    Transport* transport = nullptr;
    ObjectGuid guid;
    ObjectGuid critterGuid;
    bool IsInWorld() const { return inWorld; }
    Map* GetMap() const { return map; }
    Transport* GetTransport() const { return transport; }
    void SetTransport(Transport* t) { transport = t; }
    ObjectGuid GetGUID() const { return guid; }
    std::string GetName() const { return name; }
    std::string name = "follower";
    ObjectGuid GetCritterGUID() const { return critterGuid; }
    TypeID GetTypeId() const { return typeId; }
};

struct MovementInfo {
    struct TransportInfo { Position pos; } transport;
};
struct CreatureTemplate { uint32 flags_extra = 0; };

struct Unit;
struct Player;
struct Creature;
struct ObjectAccessor {
    static std::map<int, Player*>& players() { static std::map<int, Player*> m; return m; }
    static Player* GetPlayer(WorldObject const&, ObjectGuid g);
};
struct Unit : WorldObject {
    bool alive = true;
    bool possessed = false;
    bool inVehicle = false;
    bool vehicle = false;
    ObjectGuid ownerGuid, creatorGuid, charmerGuid;
    Unit* charmerOrOwner = nullptr;
    uint32 unitStates = 0;
    MovementInfo m_movementInfo;
    bool IsAlive() const { return alive; }
    bool isPossessed() const { return possessed; }
    bool IsVehicle() const { return vehicle; }
    bool GetVehicle() const { return inVehicle; }
    ObjectGuid GetOwnerGUID() const { return ownerGuid; }
    ObjectGuid GetCreatorGUID() const { return creatorGuid; }
    ObjectGuid GetCharmerGUID() const { return charmerGuid; }
    ObjectGuid GetCharmerOrOwnerGUID() const { return charmerGuid.value ? charmerGuid : ownerGuid; }
    Unit* GetCharmerOrOwner() const { return charmerOrOwner; }
    Player* ToPlayer();
    Player const* ToPlayer() const;
    void AddUnitState(uint32 s) { unitStates |= s; }
    void ClearUnitState(uint32 s) { unitStates &= ~s; }
};
struct Player : Unit {
    WorldSession* session = nullptr;
    bool teleporting = false;
    Player() { typeId = TYPEID_PLAYER; }
    WorldSession* GetSession() const { return session; }
    bool IsBeingTeleported() const { return teleporting; }
};
inline Player* Unit::ToPlayer() { return typeId == TYPEID_PLAYER ? static_cast<Player*>(this) : nullptr; }
inline Player const* Unit::ToPlayer() const { return typeId == TYPEID_PLAYER ? static_cast<Player const*>(this) : nullptr; }
inline Player* ObjectAccessor::GetPlayer(WorldObject const&, ObjectGuid g) {
    auto it = players().find(g.value);
    return it == players().end() ? nullptr : it->second;
}
struct Creature : Unit {
    CreatureTemplate ct;
    Creature() { typeId = TYPEID_UNIT; }
    CreatureTemplate const* GetCreatureTemplate() const { return &ct; }
    CreatureTemplate* GetCreatureTemplate() { return &ct; }
    void StopMoving() { events.push_back("stop"); }
};
struct Transport : WorldObject {
    static constexpr float FOLLOWER_BOARD_EXTENTS = 1.0f;
    static constexpr float FOLLOWER_LEAVE_EXTENTS = 2.0f;
    static constexpr float FOLLOWER_BOARD_DIST_2D = 10.0f;
    static constexpr float FOLLOWER_BOARD_DIST_Z = 3.0f;
    static constexpr float FOLLOWER_DECK_Z_TOLERANCE = 1.25f;
    bool HasUsableDisplayBounds() const;
    bool IsInsideFollowerBounds(Position const& pos, float extents) const;
    bool HasDeckSupport(Position const& pos, float tolerance = FOLLOWER_DECK_Z_TOLERANCE) const;
    static bool IsEligibleFollowerForPlayerElevator(Creature const* follower, Unit const* owner);
    bool CanBoardPlayerFollower(Creature const* follower, Unit const* owner) const;
    static bool SwitchFollowerTransport(Creature* follower, Transport* to);
    static void UpdateFollowerOnElevator(Creature* follower);
    int goType = GAMEOBJECT_TYPE_TRANSPORT;
    GameObjectTemplate info;
    Model* m_model = nullptr;
    uint32 phaseMask = 1;
    float scale = 1.0f;
    std::set<WorldObject*> staticPassengers;
    Transport() { typeId = TYPEID_GAMEOBJECT; name = "transport"; }
    int GetGoType() const { return goType; }
    GameObjectTemplate const* GetGOInfo() const { return &info; }
    float GetObjectScale() const { return scale; }
    uint32 GetPhaseMask() const { return phaseMask; }
    std::set<WorldObject*> const& GetStaticPassengers() const { return staticPassengers; }
    bool IsAtInteractDistance(Position const& p, float extents) const {
        GameObjectDisplayInfoEntry const* d = sGameObjectDisplayInfoStore.LookupEntry(info.displayId);
        if (!d) return false;
        float s = GetObjectScale();
        return p.x >= x + d->minX*s - extents && p.x <= x + d->maxX*s + extents &&
               p.y >= y + d->minY*s - extents && p.y <= y + d->maxY*s + extents &&
               p.z >= z + d->minZ*s - extents && p.z <= z + d->maxZ*s + extents;
    }
    void AddPassenger(WorldObject* p) {
        events.push_back("add");
        p->SetTransport(this);
        if (Unit* u = static_cast<Unit*>(p)) u->AddUnitState(UNIT_STATE_IGNORE_PATHFINDING);
    }
    void RemovePassenger(WorldObject* p) {
        events.push_back("remove");
        if (Unit* u = static_cast<Unit*>(p)) {
            static_cast<Creature*>(u)->m_movementInfo.transport.pos = Position();
            u->ClearUnitState(UNIT_STATE_IGNORE_PATHFINDING);
        }
        p->SetTransport(nullptr);
    }
    void CalculatePassengerOffset(float& px, float& py, float& pz, float* po = nullptr) const {
        events.push_back("offset");
        px -= x; py -= y; pz -= z;
        if (po) *po -= o;
    }
};
namespace Movement {
struct MoveSplineInit {
    Unit* unit;
    explicit MoveSplineInit(Unit* u) : unit(u) {}
    void MoveTo(float, float, float, bool, bool) { events.push_back("spline-move"); }
    void SetFacing(float) {}
    void Launch() { events.push_back("spline"); }
};
}

@@TRANSPORT_CODE@@

@@SYNC_CODE@@

static Position RepathFramePosition(Unit* owner, Unit* target) {
@@FRAME_CODE@@
    return targetFramePosition;
}

struct Env {
    Map map, otherMap;
    Transport tr, otherTr, ship;
    Creature follower, otherFollower;
    Player owner;
    Player botOwner;
    WorldSession ownerSession, botSession;
    Env() {
        setDisplay(1, -5, 5, -5, 5, -0.5f, 0.5f);   // thin elevator car
        setDisplay(2, -5, 5, -5, 5, -5.0f, 5.0f);   // tall display box (multi-floor risk)
        setDisplay(3, 0, 0, 0, 0, 0, 0);            // zero bounds fail-closed
        tr.map = &map; tr.info.displayId = 1; tr.Relocate(0, 0, 35, 0); tr.m_model = new Model(); tr.m_model->deckZ = 35;
        otherTr.map = &otherMap; otherTr.info.displayId = 1; otherTr.Relocate(0, 0, 35, 0); otherTr.m_model = new Model(); otherTr.m_model->deckZ = 35;
        ship.map = &map; ship.goType = GAMEOBJECT_TYPE_MO_TRANSPORT; ship.info.type = GAMEOBJECT_TYPE_MO_TRANSPORT; ship.info.displayId = 1;
        ship.Relocate(0, 0, 35, 0); ship.m_model = new Model(); ship.m_model->deckZ = 35;
        owner.typeId = TYPEID_PLAYER; owner.map = &map; owner.guid = { true, 10 };
        owner.Relocate(0, 0, 35, 0);
        owner.session = &ownerSession; ownerSession.bot = false;
        botOwner.typeId = TYPEID_PLAYER; botOwner.map = &map; botOwner.guid = { true, 11 };
        botOwner.Relocate(0, 0, 35, 0);
        botOwner.session = &botSession; botSession.bot = true;
        follower.map = &map; follower.guid = { false, 20 }; follower.ownerGuid = owner.guid; follower.Relocate(3, 0, 35, 0);
        otherFollower.map = &map; otherFollower.guid = { false, 21 }; otherFollower.Relocate(3, 0, 35, 0);
        ObjectAccessor::players()[10] = &owner;
        ObjectAccessor::players()[11] = &botOwner;
    }
    ~Env() { delete tr.m_model; delete otherTr.m_model; delete ship.m_model; ObjectAccessor::players().clear(); }
};

int main() {
    {
        Env e; resetEvents(); e.owner.SetTransport(&e.tr);
        // Valid boarding geometry + deck support.
        assert(e.tr.IsEligibleFollowerForPlayerElevator(&e.follower, &e.owner));
        assert(e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        // Contact geometry is mandatory: missing display and zero bounds fail closed.
        e.tr.info.displayId = 0; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.tr.info.displayId = 3; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.tr.info.displayId = 2; assert(e.tr.HasUsableDisplayBounds()); // tall box alone is not enough without deck support
        assert(e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); // deck support is still present
        // Friend/owner eligibility and distance guards.
        e.tr.info.displayId = 1;
        e.follower.Relocate(11, 0, 35, 0); assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.follower.Relocate(3, 0, 39, 0); assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.follower.Relocate(3, 0, 35, 0);
        // Follower below the deck, inside a tall GeoBox, must not board through the floor.
        e.tr.info.displayId = 2; e.follower.Relocate(3, 0, 33.5f, 0);
        assert(e.tr.IsInsideFollowerBounds(e.follower.GetPosition(), Transport::FOLLOWER_BOARD_EXTENTS));
        assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.tr.info.displayId = 1; e.follower.Relocate(3, 0, 35, 0);
        // Model missing/disabled/no hit fail closed.
        e.tr.m_model->enabled = false; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.tr.m_model->enabled = true; e.tr.m_model->hits = false; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.tr.m_model->hits = true;
        // Not a player follower / vehicle / bot / wrong map / different transport.
        e.follower.possessed = true; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); e.follower.possessed = false;
        e.follower.vehicle = true; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); e.follower.vehicle = false;
        e.follower.inVehicle = true; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); e.follower.inVehicle = false;
        e.owner.inVehicle = true; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); e.owner.inVehicle = false;
        e.follower.alive = false; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); e.follower.alive = true;
        e.follower.ownerGuid = ObjectGuid(); e.follower.creatorGuid = ObjectGuid();
        assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.follower.ownerGuid = e.owner.guid;
        assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.botOwner));
        e.owner.map = &e.otherMap; assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner)); e.owner.map = &e.map;
        e.owner.SetTransport(&e.otherTr); assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        e.owner.SetTransport(&e.tr); assert(e.tr.CanBoardPlayerFollower(&e.follower, &e.owner));
        // Ships are never managed by this transition.
        assert(!e.tr.CanBoardPlayerFollower(&e.follower, &e.owner) || e.follower.GetTransport() == nullptr);
        e.follower.SetTransport(&e.ship);
        assert(!Transport::SwitchFollowerTransport(&e.follower, &e.tr));
    }
    {
        Env e; resetEvents();
        // Attach order: stop in old frame, add passenger, transform offset, launch zero-length spline.
        e.owner.SetTransport(&e.tr);
        assert(Transport::SwitchFollowerTransport(&e.follower, &e.tr));
        assert(e.follower.GetTransport() == &e.tr);
        assert(eventPos("stop") == 0 && eventPos("add") > eventPos("stop") &&
               eventPos("offset") > eventPos("add") && eventPos("spline") > eventPos("offset"));
        assert((e.follower.unitStates & UNIT_STATE_IGNORE_PATHFINDING) != 0);
        assert(e.follower.m_movementInfo.transport.pos.GetPositionX() == 3.0f);
        // Already there -> no change.
        resetEvents();
        assert(!Transport::SwitchFollowerTransport(&e.follower, &e.tr));
        assert(events.empty());
        // Detach order: stop in old frame, remove, then spline; IGNORE_PATHFINDING restored only from template flag.
        e.follower.ct.flags_extra = CREATURE_FLAG_EXTRA_IGNORE_PATHFINDING;
        resetEvents();
        assert(Transport::SwitchFollowerTransport(&e.follower, nullptr));
        assert(e.follower.GetTransport() == nullptr);
        assert(eventPos("stop") == 0 && eventPos("remove") > eventPos("stop") &&
               eventPos("spline") > eventPos("remove"));
        assert((e.follower.unitStates & UNIT_STATE_IGNORE_PATHFINDING) != 0);
        // Invalid target must not detach from a valid elevator.
        e.follower.Relocate(3, 0, 35, 0);
        assert(Transport::SwitchFollowerTransport(&e.follower, &e.tr)); resetEvents();
        e.tr.info.displayId = 3; // zero bounds
        assert(!Transport::SwitchFollowerTransport(&e.follower, &e.otherTr));
        assert(e.follower.GetTransport() == &e.tr && events.empty());
        e.tr.info.displayId = 1;
    }
    {
        Env e; resetEvents();
        e.owner.SetTransport(&e.tr);
        e.follower.SetTransport(&e.tr);
        e.follower.SetTransport(&e.tr);
        // Stays on deck while owner is on same elevator.
        Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == &e.tr);
        // Off the car edge -> detach.
        e.follower.Relocate(20, 0, 35, 0);
        Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == nullptr);
        // A follower on stay remains aboard while the owner leaves normally.
        e.follower.Relocate(3, 0, 35, 0); e.follower.SetTransport(&e.tr);
        e.owner.SetTransport(nullptr); resetEvents();
        Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == &e.tr);
        // Owner death, loss, teleport and map change detach.
        e.owner.SetTransport(&e.tr);
        e.owner.alive = false; Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == nullptr); e.owner.alive = true;
        e.follower.SetTransport(&e.tr); e.owner.teleporting = true; Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == nullptr); e.owner.teleporting = false;
        e.follower.SetTransport(&e.tr); e.owner.map = &e.otherMap; Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == nullptr); e.owner.map = &e.map;
        e.follower.SetTransport(&e.tr); ObjectAccessor::players().erase(10);
        Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == nullptr); ObjectAccessor::players()[10] = &e.owner;
        // Dead follower detaches.
        e.follower.Relocate(3, 0, 35, 0); e.follower.SetTransport(&e.tr); e.follower.alive = false;
        Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == nullptr); e.follower.alive = true;
        // Static passengers and non-player creatures are never touched.
        e.follower.SetTransport(&e.tr); e.tr.staticPassengers.insert(&e.follower);
        e.follower.Relocate(20, 0, 35, 0); Transport::UpdateFollowerOnElevator(&e.follower);
        assert(e.follower.GetTransport() == &e.tr); e.tr.staticPassengers.clear();
        e.tr.staticPassengers.insert(&e.otherFollower);
        e.otherFollower.SetTransport(&e.tr); e.otherFollower.Relocate(20, 0, 35, 0);
        Transport::UpdateFollowerOnElevator(&e.otherFollower);
        assert(e.otherFollower.GetTransport() == &e.tr);
    }
    {
        Env e; resetEvents();
        // Multiple independent followers board and detach without shared state.
        e.owner.SetTransport(&e.tr);
        Creature second;
        second.map = &e.map; second.guid = { false, 22 }; second.ownerGuid = e.owner.guid; second.Relocate(4, 0, 35, 0);
        assert(Transport::SwitchFollowerTransport(&e.follower, &e.tr));
        assert(Transport::SwitchFollowerTransport(&second, &e.tr));
        assert(e.follower.GetTransport() == &e.tr && second.GetTransport() == &e.tr);
        assert(Transport::SwitchFollowerTransport(&e.follower, nullptr));
        assert(e.follower.GetTransport() == nullptr && second.GetTransport() == &e.tr);
    }
    {
        Env e; resetEvents();
        // Sync helper boards when owner is on an elevator and geometry/support are valid.
        e.owner.SetTransport(&e.tr);
        assert(SyncFollowerTransport(&e.follower, &e.owner));
        assert(e.follower.GetTransport() == &e.tr);
        // Repath only on owner's deck-local movement while both share the elevator.
        e.follower.m_movementInfo.transport.pos = Position(3, 0, 0, 0);
        e.owner.m_movementInfo.transport.pos = Position(0, 0, 0, 0);
        e.owner.Relocate(0, 0, 40, 0); // platform moved: world target changed, local did not
        Position p1 = RepathFramePosition(&e.follower, &e.owner);
        assert(p1.GetPositionZ() == 0 && p1.GetPositionX() == 0); // local frame, not world 40
        e.owner.m_movementInfo.transport.pos = Position(0, 1, 0, 0);
        Position p2 = RepathFramePosition(&e.follower, &e.owner);
        assert(p2.GetPositionY() == 1); // owner stepped on the car -> re-path
        // Ships use world position as before.
        e.owner.SetTransport(&e.ship);
        Position p3 = RepathFramePosition(&e.follower, &e.owner);
        assert(p3.GetPositionX() == 0 && p3.GetPositionZ() == 40);
        // Owner leaves elevator -> sync detaches; owner in vehicle -> untouched.
        e.owner.SetTransport(&e.tr); e.follower.SetTransport(&e.tr);
        e.owner.SetTransport(nullptr);
        assert(SyncFollowerTransport(&e.follower, &e.owner));
        assert(e.follower.GetTransport() == nullptr);
        e.follower.SetTransport(&e.tr); e.owner.SetTransport(&e.tr); e.owner.inVehicle = true;
        resetEvents(); assert(!SyncFollowerTransport(&e.follower, &e.owner));
        assert(e.follower.GetTransport() == &e.tr && events.empty()); e.owner.inVehicle = false;
        // Boat followers stay untouched.
        e.follower.SetTransport(&e.ship); e.owner.SetTransport(&e.tr);
        resetEvents(); assert(!SyncFollowerTransport(&e.follower, &e.owner));
        assert(e.follower.GetTransport() == &e.ship && events.empty());
    }
    return 0;
}
'''
code = code.replace('@@TRANSPORT_CODE@@', transport_code).replace('@@SYNC_CODE@@', sync_code).replace('@@FRAME_CODE@@', frame_code)
with tempfile.TemporaryDirectory(prefix='elevator-follower-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
