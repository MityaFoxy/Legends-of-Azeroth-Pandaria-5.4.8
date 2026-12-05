#!/usr/bin/env python3
"""Exercise the shared post-reward path and the actual questgiver reference with controlled game state."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
game = root / "src/server/game"
source = (game / "Entities/Player/Player.cpp").read_text()
reward = source.split("void Player::RewardQuest(", 1)[1].split("\nvoid Player::FailQuest", 1)[0]
prefix, post = reward.split("SetCanDelayTeleport(false);", 1)
assert "QuestGiverReference const giver(questGiver)" in prefix
assert prefix.index("MailSender const sender") < prefix.index("SetCanDelayTeleport(true)")
assert "SendMailTo(trans, this, sender," in prefix
ref = (game / "Quests/QuestGiverReference.cpp").read_text()
ref = ref[ref.index("QuestGiverReference::QuestGiverReference("):]
header = (game / "Quests/QuestGiverReference.h").read_text().split("class TC_GAME_API ", 1)[1].split("#endif", 1)[0]

mocks = r'''
#include <cassert>
#include <cstdint>
#include <functional>
#include <string>
#include <utility>
#include <vector>
using uint32 = uint32_t;
enum { TYPEMASK_UNIT=1, TYPEMASK_GAMEOBJECT=2, TYPEMASK_PLAYER=4, TYPEMASK_ITEM=8, QUEST_STATUS_REWARDED=6 };
struct ObjectGuid {
    uint32 value=0;
    bool IsEmpty() const { return value==0; }
    bool IsItem() const { return value==8; }
};
struct Creature; struct WorldObject; struct GameObject; struct Player;
struct Quest { bool automatic=true; bool IsAutoAccept() const { return automatic; } };
struct Object {
    ObjectGuid guid; bool destroyed=false;
    explicit Object(uint32 id):guid{id} {}
    ObjectGuid GetGUID() const { return guid; }
    bool IsDestroyedObject() const { return destroyed; }
    virtual WorldObject* ToWorldObject() { return nullptr; }
    virtual WorldObject const* ToWorldObject() const { return nullptr; }
    static WorldObject* ToWorldObject(Object* obj) { return obj ? obj->ToWorldObject():nullptr; }
    virtual Creature* ToCreature() { return nullptr; }
    virtual Creature const* ToCreature() const { return nullptr; }
    virtual GameObject* ToGameObject() { return nullptr; }
};
struct WorldObject: Object {
    using Object::Object;
    int identity=17; uint32 map=1, instance=0; bool inWorld=true, visible=true;
    uint32 GetMapId() const { return map; } uint32 GetInstanceId() const { return instance; }
    int FindMap() const { return identity; } bool IsInWorld() const { return inWorld; }
    WorldObject* ToWorldObject() override { return this; }
    WorldObject const* ToWorldObject() const override { return this; }
};
std::vector<std::string> events;
struct AI {
    void OnQuestReward(Player*,Quest const*,uint32 opt) { assert(opt==7); events.emplace_back("ai"); }
};
struct Creature: WorldObject {
    Creature():WorldObject(1) {} bool alive=true; struct AI ai;
    bool IsAlive() const { return alive; }
    Creature* ToCreature() override { return this; } Creature const* ToCreature() const override { return this; }
    struct AI* AI() { return &ai; }
};
struct GameObject: WorldObject {
    GameObject():WorldObject(2) {} struct AI ai;
    GameObject* ToGameObject() override { return this; } struct AI* AI() { return &ai; }
};
struct Menu {
    void SendQuestGiverQuestDetails(Quest const*,ObjectGuid,bool,bool) { events.emplace_back("details"); }
    void ClearMenus() {}
};
struct Player: WorldObject {
    Player():WorldObject(4) {}
    Object* available=nullptr; Quest next; bool offer=true; std::function<void()> onAccept=[]{};
    Menu menu; Menu* PlayerTalkClass=&menu;
    bool CanSeeOrDetect(WorldObject const* world) const { return world->visible; }
    void SendQuestGiverStatusMultiple() {} void SetSaveTimer(int) {}
    Quest const* GetNextQuest(Object*,Quest const*) { return offer ? &next:nullptr; }
    bool CanTakeQuest(Quest const*,bool) const { return true; } bool CanAddQuest(Quest const*,bool) const { return true; }
    void AddQuestAndCheckCompletion(Quest const*,Object*) { events.emplace_back("accept"); onAccept(); }
    void PostReward(Object* questGiver,Quest const* quest);
};
struct ObjectAccessor {
    static Object* GetObjectByTypeMask(Player& p,ObjectGuid g,int mask) {
        return p.available && p.available->guid.value==g.value && (g.value & mask) ? p.available : nullptr;
    }
};
struct Scripts {
    bool handled=false; std::function<void()> onStatus=[]{},onReward=[]{};
    void OnQuestStatusChange(Player*,Quest const*,int,int) { events.emplace_back("status"); onStatus(); }
    void OnPlayerQuestRewarded(Player*,Quest const*) { events.emplace_back("player"); }
    template<class T> bool OnQuestReward(Player*,T*,Quest const*,uint32 opt) {
        assert(opt==7); events.emplace_back("script"); onReward(); return handled;
    }
} scripts;
auto* sScriptMgr=&scripts;
'''
tests = r'''
int main() {
    Player p; Quest q; Creature npc; GameObject go; Object item(8);
    auto verify=[&](Object* obj, std::vector<std::string> expected) {
        p.available=obj; events.clear(); p.PostReward(obj,&q); assert(events==expected);
        scripts={}; p.onAccept=[]{}; p.next.automatic=true; p.offer=true;
    };
    for (WorldObject* obj : {static_cast<WorldObject*>(&npc),static_cast<WorldObject*>(&go)}) {
        verify(obj,{"status","player","script","accept","details","ai"});
        scripts.handled=true;
        verify(obj,{"status","player","script"});
        p.next.automatic=false;
        verify(obj,{"status","player","script","details","ai"});
        p.offer=false;
        verify(obj,{"status","player","script","ai"});
        scripts.onStatus=[&]{p.available=nullptr;};
        verify(obj,{"status","player"});
        scripts.onReward=[&]{p.instance=3;};
        verify(obj,{"status","player","script"}); p.instance=0;
        p.onAccept=[&]{obj->inWorld=false;};
        verify(obj,{"status","player","script","accept"}); obj->inWorld=true;
        p.onAccept=[&]{obj->destroyed=true;};
        verify(obj,{"status","player","script","accept"}); obj->destroyed=false;
        p.onAccept=[&]{obj->visible=false;};
        verify(obj,{"status","player","script","accept"});
        // A direct scripted turn-in can start with an already hidden giver.
        verify(obj,{"status","player","script","accept","details","ai"});
        obj->visible=true;
    }
    p.onAccept=[&]{npc.alive=false;}; verify(&npc,{"status","player","script","accept"});
    verify(&npc,{"status","player","script","accept","details","ai"}); // Giver was already dead at the start.
    verify(&p,{"status","player","accept","details"});
    verify(nullptr,{"status","player"}); verify(&item,{"status","player"});
    p.available=&item; QuestGiverReference held(&item); assert(held.Resolve(p)==&item);
    item.destroyed=true; assert(!held.Resolve(p)); item.destroyed=false;
    p.available=nullptr; assert(!held.Resolve(p));
    p.available=&go; QuestGiverReference giver(&go);
    p.map=2; assert(!giver.Resolve(p)); p.map=1; go.identity=19; assert(!giver.Resolve(p));
}
'''
with tempfile.TemporaryDirectory(prefix="quest-reward-callbacks-") as directory:
    cpp=Path(directory)/"callback.cpp"
    exe=Path(directory)/"callback"
    cpp.write_text(mocks + "\nclass "+header + ref +
        "\nvoid Player::PostReward(Object* questGiver,Quest const* quest) {\n"
        "const uint32 reward=7; const int oldStatus=1; QuestGiverReference const giver(questGiver);\n"+post+tests)
    subprocess.run([sys.argv[2],"-std=c++20","-UNDEBUG","-fsanitize=address,undefined","-fno-omit-frame-pointer",cpp,"-o",exe],check=True)
    subprocess.run([exe],check=True)
print("PASS: saved reward, handled and default callbacks, chain acceptance and questgiver identity")
