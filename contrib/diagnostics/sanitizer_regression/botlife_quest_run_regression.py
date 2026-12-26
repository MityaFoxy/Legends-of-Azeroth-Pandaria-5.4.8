#!/usr/bin/env python3
"""Production quest controller, hunt and reward gates against controlled native APIs."""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
module = root / "modules/mod_botlife/src"


def body(name):
    return "\n".join(line for line in (module / name).read_text().splitlines() if not line.startswith("#"))


production = "\n".join(body(name) for name in ("BotLifeQuestExecutor.cpp", "BotLifeQuestHunt.cpp", "BotLifeQuestTurnIn.cpp", "BotLifeRouteClearance.cpp"))
for forbidden in ("CompleteQuest(", "KilledMonster", "SetQuestStatus(", "TeleportTo(", "WorldDatabase", "CharacterDatabase", "RemoveActiveQuest(", "ResurrectPlayer(", "BuildPlayerRepop(", "RepopAtGraveyard("):
    assert forbidden not in production, forbidden
for forbidden in ("AreaExploredOrEventHappens(", "SendQuestUpdateAddCreditSimple(", "QuestObjectiveSatisfy(",
                  "MarkQuestObjectiveToSave(", "m_questObjectiveStatus", "SetQuestSlotState(", "CompleteQuest(",
                  "TeleportTo(", "SetQuestStatus("):
    assert forbidden not in body("BotLifeQuestRun.cpp") + body("BotLifeQuestExecutor.cpp"), forbidden
assert production.count("bot.RewardQuest(") == 1
assert "AiPlayerbot.BotLife.QuestRun.Enabled = 0" in (module.parent / "config/botlife.conf.dist").read_text()

mocks = r'''
#include "BotLife.h"
#include "BotLifeQuestObject.h"
#include "BotLifeQuestPlan.h"
#include "BotLifeTravel.h"
#include "BotLifeQuestRoster.h"
#include "BotLifeReadiness.h"
#include <cassert>
#include <cmath>
#include <limits>
#include <set>
#include <unordered_set>
#include <functional>
#include <cstring>
#include <algorithm>
#include <type_traits>
using uint32=uint32_t; using int32=int32_t;
uint32 clockMs=1;
uint32 getMSTime() { return clockMs; }
uint32 GetMSTimeDiffToNow(uint32 start) { return clockMs-start; }
#define TC_LOG_INFO(...) ((void)0)
#define TC_LOG_ERROR(...) ((void)0)
#define TC_LOG_WARN(...) ((void)0)
constexpr uint32 UNIT_STATE_ROOT=1, UNIT_STATE_STUNNED=2, UNIT_STATE_LOST_CONTROL=4;
constexpr uint32 QUEST_FLAGS_PARTY_ACCEPT=8, MAX_QUEST_LOG_SIZE=25;
constexpr uint32 BOT_STATE_COMBAT=1;
constexpr uint32 BOT_STATE_NON_COMBAT=0;
constexpr uint32 IDLE_MOTION_TYPE=0;
constexpr float INTERACTION_DISTANCE=5;
constexpr uint32 UNIT_FIELD_MIN_DAMAGE=0, UNIT_FIELD_MAX_DAMAGE=1;
constexpr uint32 UNIT_FIELD_MIN_OFF_HAND_DAMAGE=2, UNIT_FIELD_MAX_OFF_HAND_DAMAGE=3;
enum WeaponAttackType { BASE_ATTACK, OFF_ATTACK };
struct DamageStats {
    float damage=10,armorFactor=1; uint32 period=2000;
    float offDamage=0; uint32 offPeriod=2000;
    bool dual=false, mainAllowed=true, offAllowed=true;
    bool CanDualWield() const { return dual; }
    bool CanUseAttackType(uint32 attack) const { return attack==OFF_ATTACK?offAllowed:mainAllowed; }
    float GetFloatValue(uint32 field) const { return field>=2?offDamage:damage; }
    uint32 GetAttackTime(uint32 attack) const { return attack==OFF_ATTACK?offPeriod:period; }
    template<class Victim> uint32 CalcArmorReducedDamage(Victim* victim,uint32 amount,void*,uint32) const {
        return uint32(amount*victim->armorFactor);
    }
};
struct Motion { uint32 type=0; uint32 GetCurrentMovementGeneratorType() const { return type; } };
struct Spline { uint32 id=1; uint32 GetId() const { return id; } bool done=true; bool Finalized() const { return done; } };
enum QuestStatus { QUEST_STATUS_NONE, QUEST_STATUS_INCOMPLETE, QUEST_STATUS_COMPLETE, QUEST_STATUS_FAILED, QUEST_STATUS_REWARDED };
constexpr uint32 QUEST_REWARD_CHOICES_COUNT=6;
struct Quest {
    bool party=false; uint32 choices=0,package=0;
    uint32 RewardChoiceItemId[QUEST_REWARD_CHOICES_COUNT]={};
    uint32 RewardChoiceItemCount[QUEST_REWARD_CHOICES_COUNT]={};
    bool HasFlag(uint32) const { return party; }
    uint32 GetRewChoiceItemsCount() const { return choices; }
    uint32 GetQuestPackageID() const { return package; }
};
struct ItemTemplate {};
struct QuestPackageItemEntry { uint32 ItemID=0, ItemQuantity=0, DisplayType=0; };
struct Manager {
    std::set<uint32> quests{42};
    auto const* GetQuestsForAreaTrigger(uint32 id) const { return id==7 ? &quests : nullptr; }
    Quest quest; ItemTemplate item; bool missing=false,broken=false,missingItem=false;
    Quest const* GetQuestTemplate(uint32) { return missing ? nullptr : &quest; }
    ItemTemplate const* GetItemTemplate(uint32) { return missingItem ? nullptr : &item; }
    bool IsBrokenQuest(uint32) { return broken; }
} manager;
auto* sObjectMgr=&manager;
struct DB2Manager {
    std::vector<QuestPackageItemEntry const*> items, fallback;
    auto const* GetQuestPackageItems(uint32) const { return items.empty() ? nullptr : &items; }
    auto const* GetQuestPackageItemsFallback(uint32) const { return fallback.empty() ? nullptr : &fallback; }
} sDB2Manager;
struct Config {
    bool enabled=false; int32 guid=6,quest=42; std::set<std::string> conflicts;
    std::string assignments;
    std::string GetStringDefault(std::string const&,std::string const&) { return assignments; }
    bool GetBoolDefault(std::string const& key,bool) { return key.find("QuestRun")!=key.npos?enabled:conflicts.count(key); }
    int32 GetIntDefault(std::string const& key,int32) { return key.ends_with("BotGuid")?guid:quest; }
} config;
auto* sConfigMgr=&config;
struct Creature;
struct Player;
struct GameObject;
struct Map;
struct WorldObject {
    virtual ~WorldObject() = default;
    virtual bool IsInWorld() const = 0;
    virtual uint32 GetEntry() const = 0;
    virtual uint32 GetPhaseMask() const = 0;
    virtual Map* GetMap() const = 0;
    virtual bool hasInvolvedQuest(uint32) const = 0;
    virtual float GetPositionX() const = 0;
    virtual float GetPositionY() const = 0;
    virtual float GetPositionZ() const = 0;
};
struct GameObject : WorldObject {
    bool near=true;
    bool world=true,spawned=true,involved=true;
    uint32 entry=20,phase=1;
    float x=0,y=0,z=0;
    Map* map=nullptr;
    bool IsInWorld() const override { return world; }
    bool isSpawned() const { return spawned; }
    uint32 GetEntry() const override { return entry; }
    uint32 GetPhaseMask() const override { return phase; }
    Map* GetMap() const override { return map; }
    bool hasInvolvedQuest(uint32) const override { return involved; }
    float GetPositionX() const override { return x; }
    float GetPositionY() const override { return y; }
    float GetPositionZ() const override { return z; }
    bool IsAtInteractDistance(Player*) const { return near; }
};
enum class HighGuid { Player };
struct Guid { template<HighGuid> static Guid Create(uint32 id) { return {id}; } uint32 value=0; uint32 GetCounter() const { return value; } };
using ObjectGuid=Guid;
struct Map {
    std::unordered_map<uint32,Creature*> creatures;
    std::unordered_map<uint32,GameObject*> gameObjects;
    Creature* GetCreatureBySpawnId(uint32 id) { auto i=creatures.find(id); return i==creatures.end()?nullptr:i->second; }
    GameObject* GetGameObjectBySpawnId(uint32 id) { auto i=gameObjects.find(id); return i==gameObjects.end()?nullptr:i->second; }
};
struct Creature : WorldObject, DamageStats {
    Map* map=nullptr;
    bool alive=true,world=true,combat=false,evade=false,elite=false,involved=true,offers=true;
    uint32 entry=20,phase=1,level=10,owner=0;
    uint32 health=100;
    bool hostile=true;
    uint32 GetHealth() const { return health; }
    template<class T> bool IsHostileTo(T*) const { return hostile; }
    float x=0,y=0,z=0;
    std::set<uint32> taps;
    uint32 guid=11;
    Player* recipient=nullptr;
    Guid GetGUID() const { return {guid}; }
    Player* GetLootRecipient() const { return recipient; }
    bool IsAlive() const { return alive; } bool IsInWorld() const override { return world; }
    bool IsInCombat() const { return combat; } bool IsInEvadeMode() const { return evade; }
    bool isElite() const { return elite; } uint32 GetOwnerGUID() const { return owner; }
    uint32 GetEntry() const override { return entry; } uint32 GetPhaseMask() const override { return phase; }
    uint32 GetLevel() const { return level; } auto const& GetLootRecipients() const { return taps; }
    Map* GetMap() const override { return map; }
    bool hasInvolvedQuest(uint32) const override { return involved; } bool hasQuest(uint32) const { return offers; }
    float GetPositionX() const override { return x; } float GetPositionY() const override { return y; } float GetPositionZ() const override { return z; }
};
struct TestArea { uint32 ContinentID = 1; };
struct TestAreas { TestArea area; TestArea const* LookupEntry(uint32) const { return &area; } } sAreaTriggerStore;
struct TestSession { bool bot=true, logout=false; bool IsBot() const { return bot; } bool isLogingOut() const { return logout; } };
struct Player : DamageStats {
    bool inside=false, teleport=false;
    TestSession session;
    TestSession* GetSession() { return &session; }
    bool IsInAreaTrigger(TestArea const*) const { return inside; }
    bool IsAlive() const { return health>0; }
    bool IsBeingTeleported() const { return teleport; }
    bool IsInFlight() const { return false; }
    bool GetTransport() const { return false; }
    bool GetVehicle() const { return false; }
    uint32 guid=6;
    Map map;
    Motion motion; Spline spline; Spline* movespline=&spline;
    Motion* GetMotionMaster() { return &motion; }
    void UpdateAllowedPositionZ(float, float, float&) const { }
    bool world=true,removing=false,group=false,combat=false,casting=false,autorepeat=false,mounted=false;
    bool visible=true,los=true,validAttack=true,interact=true,eligibleReward=true,inventory=true,rewardEffect=true;
    bool packageSelectable=true,talkCredit=true;
    uint32 state=0,rewards=0,accepts=0,checks=0,inventoryChecks=0,lootAttempts=0,lastReward=0,talkCalls=0;
    float health=100,mana=100;
    bool usesMana=false;
    bool usableOffhand=false;
    void* GetWeaponForAttack(WeaponAttackType attack,bool usable) {
      assert(attack==OFF_ATTACK && usable); return usableOffhand?this:nullptr;
    }
    Creature* victim=nullptr;
    BotLife::QuestPlayerSnapshot snapshot;
    Player() { damage=100; snapshot.validContext=true; snapshot.mapId=1; snapshot.phaseMask=1; snapshot.progress=BotLife::QuestProgress::Active; }
    uint32 GetHealth() const { return uint32(health*10); }
    uint32 GetMaxHealth() const { return 1000; }
    bool IsInWorld() const { return world; } bool IsDuringRemoveFromWorld() const { return removing; }
    bool GetGroup() const { return group; } bool IsInCombat() const { return combat; }
    bool HasUnitState(uint32 flags) const { return state&flags; }
    bool IsNonMeleeSpellCasted(bool, bool=false, bool skipAutorepeat=false) const {
      return casting || (!skipAutorepeat && autorepeat);
    }
    bool IsMounted() const { return mounted; } float GetHealthPct() const { return health; }
    Creature* GetVictim() const { return victim; }
    void AttackStop() { victim=nullptr; }
    uint32 GetMapId() const { return snapshot.mapId; } uint32 GetPhaseMask() const { return snapshot.phaseMask; }
    uint32 GetInstanceId() const { return 0; } uint32 GetLevel() const { return 10; }
    float GetPositionX() const { return snapshot.x; } float GetPositionY() const { return snapshot.y; } float GetPositionZ() const { return snapshot.z; }
    Map* GetMap() { return &map; } Guid GetGUID() const { return {guid}; }
    bool CanSeeOrDetect(WorldObject*) const { return visible; }
    bool IsValidAttackTarget(Creature*) const { return validAttack; }
    bool IsWithinLOSInMap(WorldObject*) const { return los; }
    bool IsWithinDistInMap(WorldObject* npc,float r) const {
      float dx=npc->GetPositionX()-snapshot.x,dy=npc->GetPositionY()-snapshot.y,dz=npc->GetPositionZ()-snapshot.z;
      return dx*dx+dy*dy+dz*dz <= r*r;
    }
    bool CanInteractWithQuestGiver(WorldObject* npc) const { return interact && IsWithinDistInMap(npc,5); }
    QuestStatus GetQuestStatus(uint32) const {
      using P=BotLife::QuestProgress;
      switch(snapshot.progress) {
        case P::NotTaken:return QUEST_STATUS_NONE; case P::Active:return QUEST_STATUS_INCOMPLETE;
        case P::Complete:return QUEST_STATUS_COMPLETE; case P::Failed:return QUEST_STATUS_FAILED;
        case P::Rewarded:return QUEST_STATUS_REWARDED;
      } return QUEST_STATUS_NONE;
    }
    uint32 GetQuestObjectiveCounter(uint32 id) const {
      auto it=snapshot.counters.find(id); return it==snapshot.counters.end()?0:it->second;
    }
    bool GetQuestRewardStatus(uint32) const { return snapshot.progress==BotLife::QuestProgress::Rewarded; }
    uint32 FindQuestSlot(uint32) const { return GetQuestRewardStatus(1)?MAX_QUEST_LOG_SIZE:0; }
    bool CanRewardQuest(Quest const*,bool) { ++checks; return eligibleReward; }
    bool CanRewardQuest(Quest const*,uint32,bool) { ++inventoryChecks; return inventory; }
    bool CanSelectQuestPackageItem(QuestPackageItemEntry const*) const { return packageSelectable; }
    void RewardQuest(Quest const*,uint32 reward,WorldObject*) { ++rewards; lastReward=reward; if(rewardEffect) snapshot.progress=BotLife::QuestProgress::Rewarded; }
    void TalkedToCreature(uint32, ObjectGuid) { ++talkCalls; if (talkCredit) ++snapshot.counters[1]; }
};
using Unit=Creature;
struct TargetValue { Unit* value=nullptr; Unit* Get() { return value; } void Set(Unit* p) { value=p; } };
struct BoolValue { bool value=false; bool Get() { return value; } };
struct MockContext {
    TargetValue target; BoolValue canFightElite;
    template<class T> auto* GetValue(char const*) {
      if constexpr(std::is_same_v<T,bool>) return &canFightElite;
      else return &target;
    }
};
struct PlayerbotAI {
    Player* bot; uint32 state=0,attacks=0;
    MockContext context;
    bool HasRealPlayerMaster() const { return false; }
    bool IsRealPlayer() const { return false; }
    void ChangeEngine(uint32 s) { state=s; }
    Player* GetBot() { return bot; } uint32 GetState() const { return state; }
};
PlayerbotAI* connectedAI=nullptr; PlayerbotAI* connectedAI2=nullptr;
namespace ObjectAccessor {
    Player* FindConnectedPlayer(Guid guid) {
      if(connectedAI && guid.value==connectedAI->bot->guid) return connectedAI->bot;
      return connectedAI2 && guid.value==connectedAI2->bot->guid ? connectedAI2->bot : nullptr; }
}
PlayerbotAI* GET_PLAYERBOT_AI(Player* bot) {
    if(connectedAI && bot==connectedAI->bot) return connectedAI;
    return connectedAI2 && bot==connectedAI2->bot ? connectedAI2 : nullptr; }
uint32 areaEvents=0;
void ProcessPlayerAreaTrigger(Player* bot, uint32 id, bool entered) {
    assert(bot->inside && entered && id==7);
    ++areaEvents;
}
class AttackAction {
protected:
    PlayerbotAI* botAI; Player* bot; MockContext* context;
    AttackAction(PlayerbotAI* ai,char const*) : botAI(ai),bot(ai->bot),context(&ai->context) { }
    bool Attack(Creature* target) { assert(target); ++botAI->attacks; bot->victim=target; context->target.value=target; botAI->state=BOT_STATE_COMBAT; return true; }
};
namespace BotLife {
void LogEnhancementAbilities(PlayerbotAI&) {}
bool ProvisionMissingEquipment(PlayerbotAI&, char const*&) { return true; }
bool allowed=true;
std::set<uint32> eligible{6};
bool IsOnlyEligibleBot(uint32 guid) { return allowed && guid==6; }
bool IsEnabled() { return true; }
bool IsEligibleBot(uint32 guid) { return allowed && eligible.count(guid); }
uint32 EligibleBotCount() { return allowed ? eligible.size() : 0; }
char const* ToString(InterruptReason) { return "cancelled"; }
QuestPlayerSnapshot ReadQuestPlayer(QuestPlanData const&,Player& bot) { return bot.snapshot; }
QuestPlanData LoadQuestPlanData(uint32, bool=false) { return {}; }
Creature* FindQuestCorpse(Player& bot, ObjectGuid guid, QuestSpawn const& target) {
    auto* npc=bot.map.GetCreatureBySpawnId(target.guid);
    return npc && !npc->alive && npc->guid==guid.value ? npc : nullptr;
}
char const* TryLootQuestItem(Player& bot, Creature&, QuestPlanData const& data) {
    ++bot.lootAttempts;
    ++bot.snapshot.counters[data.objectives.front().id];
    return "looted";
}
GameObject questObject;
bool objectBusy=false;
uint32 objectChecks=0;
GameObject* FindQuestObject(Player& bot, QuestSpawn const& target) {
    if (target.guid==12) return &questObject;
    auto* go=bot.map.GetGameObjectBySpawnId(target.guid);
    return go && go->world && go->spawned && go->map==&bot.map && go->entry==target.entry &&
           (go->phase & bot.GetPhaseMask()) ? go : nullptr;
}
char const* QuestObjectApproachRejection(Player& bot, GameObject const* object) {
    if (!object || !bot.visible) return "object-unavailable";
    if (!object->near) return "object-out-of-range";
    return bot.los ? nullptr : "object-line-of-sight-blocked";
}
QuestObjectUseResult TryUseQuestObject(Player& bot, GameObject&, QuestPlanData const& data) {
    ++objectChecks;
    if (objectBusy) return {"object-not-ready",true};
    ++bot.snapshot.counters[data.objectives.front().id];
    return {"used"};
}
bool TryAcceptQuest(Player& bot,QuestPlanData const&,QuestSpawn const&,char const*& reason) {
    ++bot.accepts; bot.snapshot.progress=QuestProgress::Active; reason="accepted"; return true;
}
class NativeTravelMovement final : public TravelMovement {
    Player& bot; bool owned=false; TravelTarget target;
public:
    static inline uint32 moves=0;
    static inline TravelTarget lastTarget{};
    static inline bool route=true,valid=true,lost=false,unsafe=false,blocked=false;
    explicit NativeTravelMovement(PlayerbotAI& ai, std::function<bool()> = {}) : bot(*ai.GetBot()) { }
    bool IsValid(TravelTarget const& t) const override { return valid && bot.snapshot.validContext && t.mapId==bot.GetMapId() && t.phaseMask==bot.GetPhaseMask(); }
    bool IsBlocked() override { return bot.combat; }
    bool HasArrived(TravelTarget const& t) const override { return std::abs(t.x-bot.snapshot.x)<1 && std::abs(t.y-bot.snapshot.y)<1; }
    TravelMoveResult Move(TravelTarget const& t) override { ++moves; lastTarget=target=t; owned=route && !unsafe && !blocked;
        return blocked?TravelMoveResult::Blocked:unsafe?TravelMoveResult::UnsafeRoute:route?TravelMoveResult::Started:TravelMoveResult::NoRoute; }
    TravelMotion Poll() const override { return lost?TravelMotion::Lost:TravelMotion::Moving; }
    bool HasProgressed() const override { return true; }
    bool OwnsMovement() const override { return owned; }
    void Release() override { owned=false; }
};
Readiness ReadCombatReadiness(Player& bot) {
    Readiness s; s.level=10; s.health=bot.health; s.weapon=s.offhand=s.coreArmor=s.combatSpell=true;
    s.mana=bot.mana; s.usesMana=bot.usesMana;
    s.armorPieces=5; return s;
}
class QuestSafety {
public:
    static inline bool safe=true, stagingSafe=true;
    static inline bool offerDetour=false;
    static inline bool pendingDetour=false;
    static inline uint32 blockedTarget=0,blocker=0;
    static inline std::vector<uint32> assistants{};
    uint32 target=0;
    explicit QuestSafety(Player&) { }
    bool CanApproach(QuestSpawn const& spawn, bool = false) { return safe && (!blockedTarget || spawn.guid!=blockedTarget) && (spawn.guid || stagingSafe); }
    bool RouteSafe() { return safe; }
    void SetTarget(uint32 id) { target=id; }
    uint32 Blocker() const { return blocker; }
    std::vector<uint32> const& Assistants() const { return assistants; }
    char const* Reason() const { return blocker?"hostile-on-route":"none"; }
    void RememberDeath() { }
    bool DetourPending() const { return pendingDetour; }
    std::optional<QuestSpawn> FindDetour(QuestSpawn const&) {
      if (!offerDetour) return std::nullopt;
      offerDetour=false; return QuestSpawn{0,0,1,1,50,50,0}; }
};
enum class PreparationResult { Ready, Waiting, Failed };
class QuestPreparation {
    Player& bot;
    bool recovering=false;
public:
    explicit QuestPreparation(PlayerbotAI& ai, QuestSafety&) : bot(*ai.GetBot()) { }
    void RequireRecovery() { recovering=true; }
    bool NeedsService() const { return bot.health<(recovering?90:75); }
    PreparationResult Update(uint32) { if(NeedsService()) return PreparationResult::Waiting; recovering=false; return PreparationResult::Ready; }
    void Pause() { }
    bool ControlsMovement() const { return false; }
    bool HoldsNonCombat() const { return NeedsService(); }
    char const* Reason() const { return "preparation"; }
};
}
'''

tests = r'''
using namespace BotLife;
struct Scene {
    Player bot; PlayerbotAI ai{&bot}; Creature giver,enemy; GameObject objectGiver;
    QuestPlanData data; QuestSpawn ender{10,20,1,1,100,0,0};
    std::unique_ptr<ActivityExecutor> run;
    Scene() {
      QuestSafety::safe=QuestSafety::stagingSafe=true; QuestSafety::offerDetour=QuestSafety::pendingDetour=false;
      QuestSafety::blockedTarget=QuestSafety::blocker=0;
      manager={}; sDB2Manager.items.clear(); sDB2Manager.fallback.clear(); allowed=true; eligible={6}; clockMs=1;
      questObject.near=true; objectBusy=false; objectChecks=0;
      NativeTravelMovement::moves=0; NativeTravelMovement::route=NativeTravelMovement::valid=true;
      NativeTravelMovement::lost=NativeTravelMovement::unsafe=NativeTravelMovement::blocked=false;
      giver.map=enemy.map=&bot.map; giver.x=100; enemy.x=10; enemy.entry=30;
      objectGiver.map=&bot.map; objectGiver.x=100; objectGiver.entry=20;
      bot.map.creatures={{10,&giver},{11,&enemy}};
      bot.map.gameObjects={{10,&objectGiver}};
      data.questId=42; data.error=QuestPlanReason::None; data.starters={ender}; data.enders={ender};
      data.objectives={{1,30,1,{{11,30,1,1,10,0,0}}}};
    }
    void start() { run=MakeQuestExecutor(ai,data); run->Start(ai); }
    ActivityResult tick(uint32 elapsed=1) { clockMs+=elapsed; return run->Update(ai,elapsed); }
};
int main() {
    { Scene s; s.bot.snapshot.progress=QuestProgress::NotTaken;
      QuestSpawn alternative{22,20,1,1,140,0,0}; s.data.starters.push_back(alternative);
      s.run=MakeQuestExecutor(s.ai,s.data,alternative); s.run->Start(s.ai);
      assert(s.tick()==ActivityResult::Running);
      assert(NativeTravelMovement::lastTarget.x==140 && !s.bot.accepts); }
    {
        Scene s, s2;
        s2.bot.guid=7; eligible.insert(7);
        connectedAI=&s.ai; connectedAI2=&s2.ai;
        exploreRuns={ExploreRun{6,42,7,std::nullopt},ExploreRun{7,42,7,std::nullopt}};
        s.bot.inside=true; s2.bot.inside=true;
        ObserveQuestRunExplore(); // Login inside.
        assert(areaEvents==0);
        s.bot.inside=false; s2.bot.inside=false;
        s.bot.spline.done=false; s2.bot.spline.done=false;
        ObserveQuestRunExplore();
        ++s.bot.spline.id;
        s.bot.inside=true;
        ObserveQuestRunExplore(); // Replacement movement.
        assert(areaEvents==0);
        s.bot.inside=false;
        ObserveQuestRunExplore();
        s.bot.inside=true;
        ObserveQuestRunExplore();
        ObserveQuestRunExplore();
        assert(areaEvents==1); // Exactly one native event for an observed crossing.
        s2.bot.inside=true;
        ObserveQuestRunExplore();
        assert(areaEvents==2); // Independent second-bot crossing.
        s.bot.inside=false;
        ObserveQuestRunExplore();
        s.bot.teleport=true;
        ObserveQuestRunExplore();
        s.bot.teleport=false;
        s.bot.inside=true;
        ObserveQuestRunExplore();
        assert(areaEvents==2);
        connectedAI=connectedAI2=nullptr;
        exploreRuns.clear();
    }
    { Scene s; s.data.objectives={{1,30,1,{{11,30,1,1,10,0,0}},QuestObjectiveKind::Talk}};
      s.bot.snapshot.progress=QuestProgress::Active; s.bot.snapshot.x=10; s.enemy.hostile=false;
      s.start(); assert(s.tick()==ActivityResult::Running);
      assert(s.bot.talkCalls==1 && s.bot.snapshot.counters[1]==1);
      assert(s.tick()==ActivityResult::Running && s.bot.talkCalls==1); }
    { Scene s; s.data.objectives={{1,7,1,{{7,7,1,1,10,0,0}},QuestObjectiveKind::Explore}};
      s.bot.snapshot.progress=QuestProgress::Active; areaEvents=0; s.bot.spline.done=false;
      s.run=MakeQuestExecutor(s.ai,s.data,std::nullopt,true); s.run->Start(s.ai);
      assert(s.tick()==ActivityResult::Running); // Observe an outside spline first.
      s.bot.inside=true;
      assert(s.tick()==ActivityResult::Running && areaEvents==1); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); assert(clear.Update(1)==ClearanceResult::Running && s.ai.attacks==1);
      clockMs+=29999; assert(clear.Update(1)==ClearanceResult::Running && s.bot.victim);
      ++clockMs; assert(clear.Update(1)==ClearanceResult::Failed && !s.bot.victim && !clear.Active()); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); clear.Update(1); s.bot.combat=true;
      clockMs+=300000; assert(clear.Update(1)==ClearanceResult::Running && s.bot.victim && clear.Active()); }
    for(int guard=0;guard<7;++guard) {
      Scene s; QuestHunt hunt(s.ai); auto target=s.data.objectives[0].candidates[0];
      assert(hunt.Engage(target));
      switch(guard) {
        case 1:s.bot.combat=true;break; case 2:s.enemy.combat=true;break;
        case 3:s.bot.casting=true;break; case 4:s.bot.spline.done=false;break;
        case 5:s.ai.context.target.value=nullptr;break; case 6:s.bot.motion.type=1;break;
      }
      assert(hunt.CancelUnstartedAttack(target)==(guard==0));
      if(!guard) assert(!s.bot.victim && s.ai.state==BOT_STATE_NON_COMBAT);
      else assert(s.bot.victim==&s.enemy && s.ai.state==BOT_STATE_COMBAT);
    }
    { Scene s; s.start(); s.tick(); assert(s.ai.attacks==1);
      s.tick(29999); assert(s.bot.victim);
      s.tick(); assert(!s.bot.victim && s.ai.state==BOT_STATE_NON_COMBAT); }
    // A foreign native non-combat spline may temporarily deny the movement
    // slot. Retain BotLife's intent so base AI cannot replace that spline
    // forever; acquire the slot after the normal retry without stealing it.
    { Scene s; s.enemy.x=100; NativeTravelMovement::blocked=true; s.start();
      assert(s.tick()==ActivityResult::Running && !s.run->ControlsMovement() && s.run->HoldsNonCombat());
      NativeTravelMovement::blocked=false;
      assert(s.tick(999)==ActivityResult::Running && !s.run->ControlsMovement() && s.run->HoldsNonCombat());
      assert(s.tick(1)==ActivityResult::Running && s.run->ControlsMovement() && s.run->HoldsNonCombat()); }
    { Scene s; Creature obstacle=s.enemy; s.bot.map.creatures[12]=&obstacle;
      QuestSafety::blockedTarget=11; QuestSafety::blocker=12; QuestSafety::pendingDetour=true;
      s.start(); s.tick(); s.tick(5000);
      assert(!s.ai.attacks && !NativeTravelMovement::moves && s.run->HoldsNonCombat());
      QuestSafety::pendingDetour=false; QuestSafety::offerDetour=true;
      s.tick(5000); s.tick(); assert(NativeTravelMovement::moves==1 && !s.ai.attacks); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::NotTaken;
      QuestSafety::blockedTarget=10; s.start(); s.tick();
      assert(s.tick(180000)==ActivityResult::Failed && !s.bot.accepts && !s.bot.rewards); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::NotTaken;
      QuestSafety::blockedTarget=10; s.start(); s.tick();
      for (int i=0;i<4;++i) { s.bot.snapshot.y+=4; assert(s.tick(60000)==ActivityResult::Running); }
      assert(!s.bot.accepts && !s.bot.rewards); // Movement renews the route watchdog.
      assert(s.tick(180000)==ActivityResult::Failed); }
    // Hunt may travel longer than three minutes without synthetic quest credit.
    // Actual displacement renews only the route watchdog; stopping still fails.
    { Scene s; s.enemy.x=100; s.start(); s.tick();
      for (int i=0;i<4;++i) { s.bot.snapshot.y+=4; assert(s.tick(60000)==ActivityResult::Running); }
      assert(s.bot.snapshot.counters.empty() && !s.bot.rewards);
      assert(s.tick(180000)==ActivityResult::Failed); }
    { Scene s; QuestSafety::blockedTarget=11; QuestSafety::blocker=12; QuestSafety::offerDetour=true;
      s.start(); s.tick(); s.tick();
      assert(!s.ai.attacks && s.run->ControlsMovement());
      assert(NativeTravelMovement::lastTarget.x==50 && NativeTravelMovement::lastTarget.y==50);
      s.run->Pause(s.ai); assert(!s.run->ControlsMovement()); assert(s.run->Resume(s.ai));
      s.bot.snapshot.x=50; s.bot.snapshot.y=50; s.tick();
      assert(s.bot.snapshot.counters.empty() && !s.bot.rewards);
      QuestSafety::blockedTarget=QuestSafety::blocker=0;
      s.enemy.x=50; s.enemy.y=50; s.tick();
      assert(s.ai.attacks==1 && s.bot.victim==&s.enemy); }
    // Reaching a detour waypoint renews the bounded consecutive search budget.
    { Scene s; QuestSafety::blockedTarget=11; QuestSafety::blocker=12; s.start();
      for(int i=0;i<9;++i) {
        int moves=NativeTravelMovement::moves;
        QuestSafety::offerDetour=true; s.tick();
        if(NativeTravelMovement::moves==moves) s.tick();
        assert(NativeTravelMovement::moves==moves+1 && s.run->ControlsMovement());
        s.bot.snapshot.x=50; s.bot.snapshot.y=50; s.tick();
        s.bot.snapshot.x=0; s.bot.snapshot.y=0;
      }
      assert(!s.ai.attacks && s.bot.snapshot.counters.empty()); }
    // Admission uses only facts that are stable before combat. Playerbots owns
    // actual damage, spells, pets, movement and target execution after handoff.
    { Scene s; QuestHunt hunt(s.ai);
      auto admission=hunt.CanAttempt(s.enemy);
      assert(admission.allowed && !strcmp(admission.reason,"native-combat"));
      s.enemy.level=14; assert(hunt.CanAttempt(s.enemy).allowed); // Exactly +4 is supported.
      s.enemy.level=15; admission=hunt.CanAttempt(s.enemy);
      assert(!admission.allowed && !strcmp(admission.reason,"target-too-high-level"));
      s.enemy.level=10; s.enemy.elite=true; admission=hunt.CanAttempt(s.enemy);
      assert(!admission.allowed && !strcmp(admission.reason,"elite-target"));
      s.ai.context.canFightElite.value=true; assert(hunt.CanAttempt(s.enemy).allowed);
      s.enemy.elite=false; s.bot.health=49; admission=hunt.CanAttempt(s.enemy);
      assert(!admission.allowed && !strcmp(admission.reason,"not-ready")); }
    // Isolated obstacle: native combat owns the single target until death;
    // finishing/cancelling does not re-pull that spawn or fabricate quest credit.
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11) && clear.HoldsNonCombat()); assert(!clear.Start(10));
      assert(clear.Update(1)==ClearanceResult::Running && s.ai.attacks==1 && !clear.HoldsNonCombat());
      clear.Pause(); assert(clear.Update(1)==ClearanceResult::Running && s.ai.attacks==1);
      s.enemy.alive=false; s.bot.victim=nullptr; s.ai.state=0;
      assert(clear.Update(1)==ClearanceResult::Finished && !clear.Active());
      s.enemy.alive=true; clockMs+=5000;
      assert(clear.Attempted(11) && clear.Cleared(11) && clear.Start(11)); clear.Cancel();
      assert(!clear.Attempted(11) && !clear.Cleared(11));
      assert(s.bot.snapshot.counters.empty() && !s.bot.accepts && !s.bot.rewards); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      s.enemy.x=40; assert(clear.Start(11)); assert(clear.Update(1)==ClearanceResult::Running);
      assert(clear.ControlsMovement()); clear.Pause(); assert(!clear.ControlsMovement());
      QuestSafety::safe=false; assert(clear.Update(1)==ClearanceResult::Failed && !s.ai.attacks);
      assert(!clear.Attempted(11)); // A changed route before combat did not consume this spawn.
      QuestSafety::safe=true; clockMs+=5000; assert(clear.Start(11)); clear.Cancel(); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      s.enemy.level=15; assert(!clear.Start(11)); s.enemy.level=10;
      assert(!clear.Start(11)); clockMs+=5000; assert(clear.Start(11));
      clockMs+=60000;
      assert(clear.Update(1)==ClearanceResult::Running && clear.Active() && s.ai.attacks==1); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); clear.Update(1); s.bot.victim=nullptr; s.ai.state=0;
      clockMs+=30000; assert(clear.Update(1)==ClearanceResult::Failed && s.ai.attacks==1); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); s.bot.map.creatures.erase(11);
      assert(clear.Update(1)==ClearanceResult::Failed); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); s.enemy.level=15;
      assert(clear.Update(1)==ClearanceResult::Failed && !s.ai.attacks); }
    for (bool unsafeApproach : {false, true}) {
      Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      s.enemy.x=40; assert(clear.Start(11)); NativeTravelMovement::unsafe=true;
      assert(clear.Update(1)==ClearanceResult::Running && !clear.ControlsMovement() && !s.ai.attacks);
      NativeTravelMovement::unsafe=unsafeApproach;
      auto const result=clear.Update(1);
      assert(NativeTravelMovement::moves==2 && NativeTravelMovement::lastTarget.x==22 && !s.ai.attacks);
      if (unsafeApproach)
        assert(result==ClearanceResult::Failed && !clear.Active() && !clear.ControlsMovement());
      else {
        assert(result==ClearanceResult::Running && clear.ControlsMovement());
        s.bot.snapshot.x=22;
        assert(clear.Update(1)==ClearanceResult::Running && s.ai.attacks==1 && !clear.ControlsMovement());
      }
    }
    for(int mode=0;mode<6;++mode) {
      Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      switch(mode) { case 0:s.enemy.combat=true;break; case 1:s.enemy.taps.insert(9);break;
        case 2:s.enemy.phase=2;break; case 3:QuestSafety::safe=false;break;
        case 4:s.enemy.hostile=false;break; case 5:s.enemy.x=91;break; }
      assert(!clear.Start(11) && !s.ai.attacks);
    }
    // The 60..90m gap: bounded noncombat staging without target exemption,
    // then fresh close-range assessment and native combat, never a remote pull.
    { Scene s; s.enemy.x=70; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(!hunt.RouteObstacle(11)); assert(clear.Start(11));
      assert(hunt.Safety().target==0 && !s.ai.attacks);
      assert(clear.Update(1)==ClearanceResult::Running);
      assert(hunt.Safety().target==0 && NativeTravelMovement::lastTarget.x==20);
      s.bot.snapshot.x=20;
      assert(clear.Update(1)==ClearanceResult::Running && !s.ai.attacks);
      assert(hunt.Safety().target==11 && NativeTravelMovement::lastTarget.x==70);
      s.bot.snapshot.x=51;
      assert(clear.Update(1)==ClearanceResult::Running && s.ai.attacks==1);
      assert(!clear.ControlsMovement() && s.bot.snapshot.counters.empty()); }
    { Scene s; s.enemy.x=70; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      QuestSafety::stagingSafe=false;
      assert(!clear.Start(11) && !NativeTravelMovement::moves && !s.ai.attacks); }
    { Scene s; s.enemy.x=70; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); clear.Update(1); QuestSafety::stagingSafe=false;
      assert(clear.Update(1)==ClearanceResult::Failed && !clear.ControlsMovement() && !s.ai.attacks); }
    { Scene s; s.enemy.x=70; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); clear.Update(1); s.bot.snapshot.x=20;
      QuestSafety::blockedTarget=11; // Newly visible neighbour vetoes close-range approach.
      assert(clear.Update(1)==ClearanceResult::Failed && !s.ai.attacks); }
    { Scene s; s.enemy.x=70; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      assert(clear.Start(11)); clear.Update(1); s.enemy.x=100;
      assert(clear.Update(1)==ClearanceResult::Failed && !clear.ControlsMovement()); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      s.bot.map.creatures[20]=&s.enemy;
      assert(clear.Start(20)); clear.Cancel(); clockMs+=5000;
      assert(!clear.Attempted(20) && clear.Start(20)); clear.Cancel(); }
    { Scene s; QuestHunt hunt(s.ai); RouteClearance clear(s.ai,hunt);
      for(uint32 id=20;id<24;++id) { s.bot.map.creatures[id]=&s.enemy;
        assert(clear.Start(id)); clockMs+=60000; clear.Cancel(); }
      s.bot.map.creatures[24]=&s.enemy; assert(clear.Start(24)); clear.Cancel(); }
    // Controller preserves quest target/counters across the obstacle and rests
    // before engaging the original target. Here safety itself is an API mock;
    // real neighbour/spline policy is covered in preparation/travel regressions.
    { Scene s; Creature obstacle=s.enemy; obstacle.entry=31;
      s.bot.map.creatures[12]=&obstacle; QuestSafety::blockedTarget=11; QuestSafety::blocker=12;
      s.start(); s.tick(); assert(!s.ai.attacks); s.tick(); assert(s.bot.victim==&obstacle && s.ai.attacks==1);
      s.run->Pause(s.ai); obstacle.alive=false; s.bot.victim=nullptr; s.ai.state=0; s.bot.health=80;
      assert(s.run->Resume(s.ai)); s.tick(); QuestSafety::blockedTarget=QuestSafety::blocker=0;
      s.tick(); assert(s.ai.attacks==1); s.bot.health=90; s.tick();
      assert(s.bot.victim==&s.enemy && s.ai.attacks==2 && s.bot.snapshot.counters.empty()); }
    // If fresh revalidation rejects a blocker already attempted by clearance,
    // retire the quest spawn instead of repeating the same impossible route.
    { Scene s; Creature obstacle=s.enemy; obstacle.entry=31;
      s.bot.map.creatures[12]=&obstacle; QuestSafety::blockedTarget=11; QuestSafety::blocker=12;
      s.start(); s.tick(); QuestSafety::safe=false; s.tick();
      QuestSafety::safe=true; assert(s.tick(45000)==ActivityResult::Running);
      assert(!s.ai.attacks && NativeTravelMovement::moves==0);
      assert(s.tick(5000)==ActivityResult::Running && NativeTravelMovement::moves==0); }
    { Scene s; Creature obstacle=s.enemy; s.bot.map.creatures[12]=&obstacle;
      QuestSafety::blockedTarget=11; QuestSafety::blocker=12; s.start(); s.tick();
      assert(s.run->SuspendForDeath(s.ai)); assert(!s.run->ControlsMovement());
      assert(s.bot.snapshot.progress==QuestProgress::Active && s.bot.snapshot.counters.empty());
      s.tick(5000); assert(!s.ai.attacks); }
    { Scene s; Creature obstacle=s.enemy; s.bot.map.creatures[12]=&obstacle;
      QuestSafety::blockedTarget=11; QuestSafety::blocker=12; s.start(); s.tick();
      assert(s.tick(180000)==ActivityResult::Running && s.ai.attacks==1); }
    { Scene s; s.bot.health=40; s.start();
      assert(s.tick()==ActivityResult::Running && !s.ai.attacks && s.run->HoldsNonCombat());
      assert(s.bot.snapshot.progress==QuestProgress::Active && s.bot.snapshot.counters.empty());
      s.bot.health=100; s.tick(); assert(s.ai.attacks==1); }
    { Scene s; QuestSafety::safe=false; s.start();
      assert(s.tick()==ActivityResult::Running && !s.ai.attacks && !NativeTravelMovement::moves && s.run->HoldsNonCombat());
      assert(s.tick(180000)==ActivityResult::Failed && !s.bot.accepts && !s.bot.rewards); }
    // Unsafe spline is not an eight-attempt navigation failure. Hold base
    // noncombat, then reconsider the target after (not before) its cooldown.
    { Scene s; s.enemy.x=100; NativeTravelMovement::unsafe=true; s.start();
      assert(s.tick()==ActivityResult::Running && NativeTravelMovement::moves==1);
      assert(s.run->HoldsNonCombat() && !s.run->ControlsMovement() && !s.ai.attacks);
      NativeTravelMovement::unsafe=false; s.enemy.x=10;
      assert(s.tick(44999)==ActivityResult::Running && !s.ai.attacks && NativeTravelMovement::moves==1);
      assert(s.tick(1)==ActivityResult::Running && s.ai.attacks==1);
      assert(s.bot.snapshot.counters.empty() && !s.bot.accepts && !s.bot.rewards); }
    // One unsafe route may be a patrol. A second failure after the full defer
    // retires that spawn for this QuestRun instead of cycling indefinitely.
    { Scene s; s.enemy.x=100; NativeTravelMovement::unsafe=true; s.start();
      assert(s.tick()==ActivityResult::Running && NativeTravelMovement::moves==1);
      assert(s.tick(44999)==ActivityResult::Running && NativeTravelMovement::moves==1);
      assert(s.tick(1)==ActivityResult::Running && NativeTravelMovement::moves==2);
      for(int i=0;i<12;++i) assert(s.tick(5000)==ActivityResult::Running);
      assert(s.tick(5000)==ActivityResult::Failed);
      assert(NativeTravelMovement::moves==2 && !s.ai.attacks && !s.bot.rewards); }
    // A threat discovered on an already owned route also defers, rather
    // than permanently retiring, the quest target.
    { Scene s; s.enemy.x=100; s.start(); s.tick(); assert(s.run->ControlsMovement());
      QuestSafety::safe=false; s.tick(); assert(s.run->HoldsNonCombat() && !s.run->ControlsMovement());
      QuestSafety::safe=true; s.enemy.x=10; s.tick(44999); assert(!s.ai.attacks);
      s.tick(1); assert(s.ai.attacks==1); }
    { Scene s; clockMs=UINT32_MAX-20000; s.enemy.x=100; NativeTravelMovement::unsafe=true; s.start(); s.tick();
      NativeTravelMovement::unsafe=false; s.enemy.x=10;
      s.tick(44999); assert(!s.ai.attacks); s.tick(1); assert(s.ai.attacks==1); }
    // An accessible quest stone does not require walking to its model origin.
    for (int mode=0;mode<5;++mode) {
      Scene s; s.data.enders.front().isGameObject=true;
      s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=97.2f;
      QuestSafety::blockedTarget=10;
      if (mode==1) s.bot.snapshot.x=90;
      if (mode==2) s.bot.los=false;
      if (mode==3) s.bot.combat=true;
      if (mode==4) s.bot.visible=false;
      s.start(); auto result=s.tick();
      if (mode==0) {
        assert(result==ActivityResult::Completed && s.bot.rewards==1);
        assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1);
      }
      else assert(s.bot.rewards==0);
      assert(!s.ai.attacks && !NativeTravelMovement::moves);
    }
    // A live NPC within interaction range can take the quest before any travel is issued.
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=96.9f;
      s.start(); assert(s.tick()==ActivityResult::Completed);
      assert(s.bot.rewards==1 && !NativeTravelMovement::moves);
      assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1); }
    // The spawn can walk away from its recorded location or be hidden by a wall.
    for (bool blockedLos : {false,true}) {
      Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=96.9f;
      if (blockedLos) s.bot.los=false; else s.giver.x=115;
      s.start(); assert(s.tick()==ActivityResult::Running);
      assert(!s.bot.rewards && NativeTravelMovement::moves==1);
    }
    // TurnIn safety waits are bounded, throttle checks and preserve COMPLETE.
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.enemy.x=70;
      QuestSafety::blockedTarget=10; QuestSafety::blocker=11; s.start(); s.tick(); s.tick();
      assert(!s.ai.attacks && NativeTravelMovement::lastTarget.x==20);
      s.bot.snapshot.x=20; s.tick(); s.bot.snapshot.x=51; s.tick();
      assert(s.ai.attacks==1 && s.bot.snapshot.progress==QuestProgress::Complete);
      s.enemy.alive=false; s.bot.victim=nullptr; s.ai.state=0; s.tick();
      QuestSafety::blockedTarget=QuestSafety::blocker=0; s.tick();
      assert(s.run->ControlsMovement() && NativeTravelMovement::lastTarget.x==100);
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1 && !s.bot.accepts);
      assert(s.bot.snapshot.counters.empty()); }
    // Long quest travel legs get a 300 s budget, bounded by the QuestRun cap.
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=50;
      s.start(); assert(s.tick(1000)==ActivityResult::Running && s.run->ControlsMovement());
      for(int i=0;i<13;++i) { s.bot.snapshot.y+=4; assert(s.tick(10000)==ActivityResult::Running); }
      assert(!s.bot.rewards);
      for(int i=0;i<16;++i) { s.bot.snapshot.y+=4; assert(s.tick(10000)==ActivityResult::Running); }
      assert(s.tick(10000)==ActivityResult::Failed); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; NativeTravelMovement::unsafe=true; s.start();
      assert(s.tick()==ActivityResult::Running && NativeTravelMovement::moves==1 && s.run->HoldsNonCombat());
      for(int i=0;i<100;++i) assert(s.tick()==ActivityResult::Running);
      assert(NativeTravelMovement::moves==1 && s.bot.snapshot.progress==QuestProgress::Complete);
      NativeTravelMovement::unsafe=false; s.tick(5000);
      assert(s.run->ControlsMovement() && NativeTravelMovement::moves==2);
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1); }
    // A second unsafe return route is still throttled. The only ender must not
    // be retired and reselected in a hot loop while the route remains unsafe.
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; NativeTravelMovement::unsafe=true; s.start();
      assert(s.tick()==ActivityResult::Running && NativeTravelMovement::moves==1);
      assert(s.tick(5000)==ActivityResult::Running && NativeTravelMovement::moves==2);
      for(int i=0;i<100;++i) assert(s.tick()==ActivityResult::Running);
      assert(NativeTravelMovement::moves==2 && s.bot.snapshot.progress==QuestProgress::Complete);
      NativeTravelMovement::unsafe=false; s.tick(5000);
      assert(s.run->ControlsMovement() && NativeTravelMovement::moves==3);
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1); }
    // Rejected splines do not consume visits, but repeated unsafe choices
    // without displacement are now bounded by the route watchdog.
    { Scene s; s.enemy.x=100; s.data.objectives[0].amount=1000;
      s.data.objectives[0].candidates.clear();
      for(uint32 id=200;id<230;++id)
        s.data.objectives[0].candidates.push_back({id,30,1,1,100,0,0});
      NativeTravelMovement::unsafe=true; s.start();
      for(int i=0;i<30;++i) assert(s.tick(5000)==ActivityResult::Running);
      assert(NativeTravelMovement::moves==30 && !s.ai.attacks);
      assert(s.tick(180000)==ActivityResult::Failed);
    }
    // Real controller continues an accepted quest; the test simulates native kill
    // credit externally. Without that external update, it cannot advance to reward.
    { Scene s; s.start(); assert(s.tick()==ActivityResult::Running && s.ai.attacks==1 && !s.bot.accepts);
      assert(s.bot.snapshot.counters.empty() && !s.bot.rewards && !s.run->ControlsMovement());
      s.bot.combat=true; s.run->Pause(s.ai); s.enemy.alive=false;
      s.bot.snapshot.counters[1]=1; s.bot.snapshot.progress=QuestProgress::Complete;
      s.bot.combat=false; s.bot.victim=nullptr; s.ai.state=0; assert(s.run->Resume(s.ai));
      assert(s.tick()==ActivityResult::Running && s.run->ControlsMovement());
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1);
      assert(s.bot.checks==1 && s.bot.inventoryChecks==1);
      for(int i=0;i<5;++i) assert(s.tick()==ActivityResult::Completed);
      assert(s.bot.rewards==1 && s.bot.accepts==0); }
    { Scene s; s.data.objectives[0].kind=QuestObjectiveKind::Loot; s.enemy.recipient=&s.bot;
      s.start(); s.tick(); assert(s.ai.attacks==1 && !s.bot.lootAttempts);
      s.bot.combat=true; s.run->Pause(s.ai); s.enemy.alive=false;
      s.bot.combat=false; s.bot.victim=nullptr; s.ai.state=0; assert(s.run->Resume(s.ai));
      assert(s.run->HoldsNonCombat());
      assert(s.tick()==ActivityResult::Running && s.run->ControlsMovement() && !s.bot.lootAttempts);
      s.bot.snapshot.x=s.enemy.x;
      assert(s.tick()==ActivityResult::Running && s.bot.lootAttempts==1 && s.bot.snapshot.counters[1]==1);
      s.tick(); assert(s.bot.lootAttempts==1 && !s.bot.rewards); }
    { Scene s; s.data.objectives[0].kind=QuestObjectiveKind::Loot;
      s.start(); s.tick(); s.enemy.alive=false; s.bot.victim=nullptr; s.ai.state=0;
      assert(s.run->Resume(s.ai));
      s.tick(); assert(!s.bot.lootAttempts && s.bot.snapshot.counters.empty()); }
    { Scene s; s.data.objectives={{1,40,1,{{12,40,1,1,10,0,0}},QuestObjectiveKind::GameObject}};
      questObject.near=false; s.start();
      assert(s.tick()==ActivityResult::Running && s.run->ControlsMovement() && !s.ai.attacks);
      questObject.near=true; s.bot.snapshot.x=10;
      assert(s.tick()==ActivityResult::Running && s.bot.snapshot.counters[1]==1 && !s.bot.rewards);
      assert(s.tick()==ActivityResult::Running && s.bot.snapshot.counters[1]==1 && !s.ai.attacks);
      s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1); }
    for (bool stillBusy : {false,true}) {
      Scene s; s.data.objectives={{1,40,1,{{12,40,1,1,10,0,0}},QuestObjectiveKind::GameObject}};
      s.bot.snapshot.x=10; objectBusy=true; s.start();
      assert(s.tick()==ActivityResult::Running && objectChecks==1 && s.bot.snapshot.counters.empty());
      objectBusy=stillBusy;
      assert(s.tick(44999)==ActivityResult::Running && objectChecks==1);
      assert(s.tick()==ActivityResult::Running && objectChecks==2);
      if (stillBusy)
        assert(s.tick()==ActivityResult::Failed && objectChecks==2 && s.bot.snapshot.counters.empty());
      else
        assert(s.tick()==ActivityResult::Running && objectChecks==2 && s.bot.snapshot.counters[1]==1);
    }
    // New quest acquisition is one stage, never the terminal result.
    { Scene s; s.bot.snapshot.progress=QuestProgress::NotTaken; s.bot.snapshot.x=100; s.start();
      assert(s.tick()==ActivityResult::Running && s.bot.accepts==1 && !s.bot.rewards);
      s.tick(); assert(s.bot.accepts==1 && s.run->ControlsMovement()); }
    // A completed quest at startup can be turned in; rewarded quests cannot be repeated.
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100; s.start();
      assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Rewarded; s.start();
      assert(s.tick()==ActivityResult::Failed && !s.bot.rewards && !s.bot.accepts); }
    { Scene s; s.start(); s.bot.snapshot.progress=QuestProgress::NotTaken;
      assert(s.tick()==ActivityResult::Failed && !s.bot.accepts); }
    { Scene s; s.start(); s.bot.snapshot.progress=QuestProgress::Failed; assert(s.tick()==ActivityResult::Failed); }
    // Native complete, not just a filled counter, is required.
    { Scene s; s.bot.snapshot.counters[1]=1; s.start(); s.tick();
      assert(!s.bot.rewards && !s.ai.attacks); assert(s.tick(180000)==ActivityResult::Failed); }
    { Scene s; s.enemy.alive=false; s.start(); assert(s.tick()==ActivityResult::Running);
      assert(s.tick(180000)==ActivityResult::Failed && !s.bot.rewards); }
    { Scene s; s.start(); s.tick(); s.run->Pause(s.ai); s.enemy.alive=false;
      s.bot.victim=nullptr; s.ai.state=0; assert(s.run->Resume(s.ai));
      assert(s.tick(180000)==ActivityResult::Failed && !s.bot.rewards && s.bot.snapshot.counters.empty()); }
    { Scene s; s.start(); assert(s.tick(1800000)==ActivityResult::Failed); }
    { Scene s; s.bot.map.creatures.clear(); s.data.objectives[0].candidates.clear();
      for(uint32 i=1;i<=130;++i) s.data.objectives[0].candidates.push_back({i,30,1,1,0,0,0});
      s.start(); for(int i=0;i<128;++i) assert(s.tick()==ActivityResult::Running);
      assert(s.tick()==ActivityResult::Failed && !s.ai.attacks && !s.bot.rewards); }
    // Travel interruption/revalidation never steals combat or ignores changed context.
    { Scene s; s.enemy.x=100; s.start(); s.tick(); assert(s.run->ControlsMovement());
      s.run->Pause(s.ai); assert(!s.run->ControlsMovement()); s.bot.snapshot.phaseMask=2;
      assert(!s.run->Resume(s.ai) && !s.bot.rewards); }
    { Scene s; s.enemy.x=100; s.start(); s.tick(); NativeTravelMovement::lost=true;
      assert(s.tick()==ActivityResult::Failed); }
    { Scene s; s.start(); s.run->Interrupt(s.ai,InterruptReason::Death);
      assert(s.tick()==ActivityResult::Failed && s.ai.attacks==0 && !s.bot.rewards); }
    // Both native reward checks and every live interaction gate are necessary.
    for(int mode=0;mode<23;++mode) {
      Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      switch(mode) {
        case 0:s.bot.snapshot.progress=QuestProgress::Active;break;
        case 1:s.bot.snapshot.progress=QuestProgress::Rewarded;break;
        case 2:s.bot.combat=true;break; case 3:s.bot.state=UNIT_STATE_ROOT;break;
        case 4:s.bot.casting=true;break; case 5:s.giver.alive=false;break;
        case 6:s.giver.world=false;break; case 7:s.giver.combat=true;break;
        case 8:s.giver.entry=99;break; case 9:s.giver.phase=2;break;
        case 10:s.bot.visible=false;break; case 11:s.giver.involved=false;break;
        case 12:s.bot.los=false;break; case 13:s.bot.snapshot.x=0;break;
        case 14:s.bot.eligibleReward=false;break; case 15:s.bot.inventory=false;break;
        case 16:manager.broken=true;break; case 17:manager.quest.choices=1;break;
        case 18:manager.quest.package=1;break; case 19:s.bot.group=true;break;
        case 20:s.bot.map.creatures.erase(10);break; case 21:manager.missing=true;break;
        case 22:s.bot.autorepeat=true;break;
      }
      char const* reason=nullptr; assert(!TryTurnInQuest(s.bot,s.data,s.ender,reason)); assert(!s.bot.rewards);
      if(mode==2) assert(std::string(reason)=="interaction-in-combat");
      if(mode==3) assert(std::string(reason)=="interaction-control-blocked");
      if(mode==4) assert(std::string(reason)=="interaction-cast-active");
      if(mode==22) assert(std::string(reason)=="interaction-autorepeat-active");
    }
    // Static GameObject quest enders use the same live interaction and native
    // reward gates as Creature enders, and must resolve from the current map.
    for(int mode=0;mode<8;++mode) {
      Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      s.ender.isGameObject=true;
      switch(mode) {
        case 0:s.bot.map.gameObjects.erase(10);break;
        case 1:s.objectGiver.world=false;break;
        case 2:s.objectGiver.spawned=false;break;
        case 3:s.objectGiver.entry=99;break;
        case 4:s.objectGiver.map=nullptr;break;
        case 5:s.objectGiver.phase=2;break;
        case 6:s.bot.visible=false;break;
        case 7:s.objectGiver.involved=false;break;
      }
      char const* reason=nullptr;
      assert(!TryTurnInQuest(s.bot,s.data,s.ender,reason) && !s.bot.rewards);
    }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      s.ender.isGameObject=true; char const* reason=nullptr;
      assert(TryTurnInQuest(s.bot,s.data,s.ender,reason) && s.bot.rewards==1);
      assert(s.bot.checks==1 && s.bot.inventoryChecks==1); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      manager.quest.choices=1;
      manager.quest.RewardChoiceItemId[0]=1001; manager.quest.RewardChoiceItemCount[0]=2;
      char const* reason=nullptr;
      assert(TryTurnInQuest(s.bot,s.data,s.ender,reason) && s.bot.rewards==1 && s.bot.lastReward==1001); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      manager.quest.choices=1;
      manager.quest.RewardChoiceItemId[0]=1001; manager.quest.RewardChoiceItemCount[0]=2;
      s.bot.inventory=false; char const* reason=nullptr;
      assert(!TryTurnInQuest(s.bot,s.data,s.ender,reason) && !s.bot.rewards);
      assert(std::string(reason)=="reward-choice-unavailable"); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      manager.quest.package=1; QuestPackageItemEntry item{1002,2,0};
      sDB2Manager.items={&item}; char const* reason=nullptr;
      assert(TryTurnInQuest(s.bot,s.data,s.ender,reason) && s.bot.rewards==1 && s.bot.lastReward==1002); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      manager.quest.package=1; s.bot.packageSelectable=false;
      QuestPackageItemEntry item{1002,2,0}; QuestPackageItemEntry fallback{1003,1,0};
      sDB2Manager.items={&item}; sDB2Manager.fallback={&fallback}; char const* reason=nullptr;
      assert(TryTurnInQuest(s.bot,s.data,s.ender,reason) && s.bot.rewards==1 && s.bot.lastReward==1003); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100;
      manager.quest.package=1; char const* reason=nullptr;
      assert(!TryTurnInQuest(s.bot,s.data,s.ender,reason) && !s.bot.rewards);
      assert(std::string(reason)=="reward-package-unavailable"); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.bot.snapshot.x=100; s.bot.rewardEffect=false;
      s.start(); assert(s.tick()==ActivityResult::Failed && s.bot.rewards==1);
      s.tick(); assert(s.bot.rewards==1); }
    // Live hunt cannot target dead/tapped/friendly/hidden/overpowering/owned creatures,
    // or attack remotely through a wall. Credit aliases come only from catalog.
    for(int mode=0;mode<18;++mode) {
      Scene s; QuestHunt hunt(s.ai);
      switch(mode) {
        case 0:s.enemy.alive=false;break; case 1:s.enemy.combat=true;break;
        case 2:s.enemy.evade=true;break; case 3:s.enemy.elite=true;s.enemy.health=100000;break;
        case 4:s.enemy.owner=5;break; case 5:s.enemy.level=15;break;
        case 6:s.enemy.taps.insert(9);break; case 7:s.bot.validAttack=false;break;
        case 8:s.bot.visible=false;break; case 9:s.bot.los=false;break;
        case 10:s.enemy.x=21;break; case 11:s.bot.health=49;break;
        case 12:s.bot.mounted=true;break; case 13:s.enemy.phase=2;break;
        case 14:s.enemy.entry=31;break; case 15:s.bot.state=UNIT_STATE_STUNNED;break;
        case 16:s.bot.motion.type=1;break; case 17:s.bot.spline.done=false;break;
      }
      assert(!hunt.Engage(s.data.objectives[0].candidates[0]) && !s.ai.attacks);
    }
    { Scene s; QuestHunt hunt(s.ai); auto chosen=hunt.Choose(s.data,s.bot.snapshot,{}); assert(chosen && chosen->guid==11);
      assert(!hunt.Choose(s.data,s.bot.snapshot,{11})); s.bot.snapshot.counters[1]=1;
      assert(!hunt.Choose(s.data,s.bot.snapshot,{})); }
    { Scene s; s.data.objectives[0].entry=999; QuestHunt hunt(s.ai);
      assert(hunt.Choose(s.data,s.bot.snapshot,{})->entry==30); } // Native KillCredit alias represented in catalog.
    // Death retains native progress, invalidates the lethal target, and does not
    // issue movement/attacks/rewards during recovery. A new target is chosen after resuming.
    { Scene s; s.data.objectives[0].amount=2; s.bot.snapshot.counters[1]=1;
      s.data.objectives[0].candidates.push_back({12,30,1,1,60,0,0});
      s.start(); s.tick(); assert(s.ai.attacks==1);
      s.run->Pause(s.ai); clockMs+=240000; // Long combat before death is not instant failure on revival.
      assert(s.run->SuspendForDeath(s.ai));
      assert(!s.run->ControlsMovement());
      auto moves=NativeTravelMovement::moves;
      clockMs+=240000; assert(s.run->SuspendForDeath(s.ai)); // Duplicate observation must not restart clock.
      assert(s.tick()==ActivityResult::Running && NativeTravelMovement::moves==moves && s.ai.attacks==1);
      assert(s.bot.snapshot.counters[1]==1 && s.bot.accepts==0 && s.bot.rewards==0);
      s.bot.victim=nullptr; s.ai.state=0;
      assert(s.run->Resume(s.ai)); assert(s.tick()==ActivityResult::Running);
      assert(s.ai.attacks==2); // One death is not permanent retirement; mock safety allows retry after cooldown.
      s.bot.snapshot.counters[1]=2; s.bot.snapshot.progress=QuestProgress::Complete;
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1);
      assert(!s.run->SuspendForDeath(s.ai)); }
    // Recovery time does not consume the 30-minute quest budget. New progress window stays finite.
    { Scene s; s.enemy.alive=false; s.start(); clockMs+=1700000;
      assert(s.run->SuspendForDeath(s.ai)); clockMs+=200000; assert(s.run->Resume(s.ai));
      assert(s.tick()==ActivityResult::Running);
      assert(s.tick(100000)==ActivityResult::Failed); } // Existing work budget retained, not reset.
    { Scene s; s.enemy.alive=false; s.start(); assert(s.run->SuspendForDeath(s.ai));
      clockMs+=400000; assert(s.run->Resume(s.ai)); assert(s.tick()==ActivityResult::Running);
      assert(s.tick(180000)==ActivityResult::Failed); }
    { Scene s; s.start(); assert(s.run->SuspendForDeath(s.ai)); clockMs+=599999;
      assert(!s.run->IsDeathRecoveryExpired()); assert(s.run->SuspendForDeath(s.ai)); ++clockMs;
      assert(s.run->IsDeathRecoveryExpired() && !s.run->Resume(s.ai)); }
    // Repeat deaths cannot defeat the separate absolute 45-minute guard.
    { Scene s; s.start();
      for(int i=0;i<5;++i) { assert(s.run->SuspendForDeath(s.ai)); clockMs+=500000; assert(s.run->Resume(s.ai)); }
      assert(s.run->SuspendForDeath(s.ai)); clockMs+=200000;
      assert(s.run->IsDeathRecoveryExpired() && !s.run->Resume(s.ai)); }
    // Clock wrap, death before acceptance and death on the way to turn-in.
    { Scene s; clockMs=std::numeric_limits<uint32>::max()-100000; s.start();
      assert(s.run->SuspendForDeath(s.ai)); clockMs+=300000;
      assert(!s.run->IsDeathRecoveryExpired() && s.run->Resume(s.ai)); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::NotTaken; s.start(); s.tick();
      assert(s.run->SuspendForDeath(s.ai)); clockMs+=200000; assert(s.run->Resume(s.ai));
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Running && s.bot.accepts==1); }
    { Scene s; s.bot.snapshot.progress=QuestProgress::Complete; s.start(); s.tick();
      assert(s.run->SuspendForDeath(s.ai)); clockMs+=200000; assert(s.run->Resume(s.ai));
      s.bot.snapshot.x=100; assert(s.tick()==ActivityResult::Completed && s.bot.rewards==1); }
    for(int mode=0;mode<5;++mode) {
      Scene s; s.start(); assert(s.run->SuspendForDeath(s.ai));
      switch(mode) {
        case 0:s.bot.snapshot.progress=QuestProgress::NotTaken;break;
        case 1:s.bot.snapshot.progress=QuestProgress::Rewarded;break;
        case 2:s.bot.snapshot.progress=QuestProgress::Failed;break;
        case 3:++s.bot.snapshot.phaseMask;break;
        case 4:allowed=false;break;
      }
      assert(!s.run->Resume(s.ai) && !s.bot.accepts && !s.bot.rewards);
    }
    // Five independent executors: credit, cancellation and reward never leak between bots.
    { Scene bots[5]; eligible={6,7,8,9,10};
      for(uint32 i=0;i<5;++i) { bots[i].bot.guid=6+i; bots[i].start(); bots[i].tick(); }
      for(auto& s : bots) assert(s.ai.attacks==1 && !s.bot.rewards && s.bot.snapshot.counters.empty());
      auto& done=bots[0]; done.bot.victim=nullptr; done.ai.state=0;
      done.bot.snapshot.counters[1]=1; done.bot.snapshot.progress=QuestProgress::Complete;
      done.bot.snapshot.x=100; assert(done.tick()==ActivityResult::Completed && done.bot.rewards==1);
      eligible.erase(7); assert(bots[1].tick()==ActivityResult::Failed);
      for(int i=2;i<5;++i) assert(bots[i].tick()==ActivityResult::Running && !bots[i].bot.rewards);
      assert(done.bot.rewards==1 && !bots[1].bot.rewards);
    }
    // Opt-in must fail closed for every competing mode, invalid ID or allowlist.
    { Scene s; LoadQuestRunConfig(); assert(!IsQuestRunEnabled() && !GetQuestRunBotGuid());
      config.enabled=true; LoadQuestRunConfig(); assert(IsQuestRunEnabled() && GetQuestRunBotGuid()==6);
      for(auto name : {"TravelTest", "QuestPlan", "QuestAcquire"}) {
        config.conflicts={std::string("AiPlayerbot.BotLife.")+name+".Enabled"};
        LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      }
      config.conflicts.clear(); config.guid=-1; LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      config.guid=9; LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      config.guid=6; config.quest=0; LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      config.quest=42; allowed=false; LoadQuestRunConfig(); assert(!IsQuestRunEnabled()); }
    { Scene s; config={}; config.enabled=true; config.guid=config.quest=0;
      eligible={6,7,8,9,10}; config.assignments="6:42,7:43,8:42,9:44,10:45";
      LoadQuestRunConfig(); assert(IsQuestRunEnabled() && !GetQuestRunBotGuid());
      assert((GetQuestRunBotGuids()==std::vector<uint32>{6,7,8,9,10}));
      InitializeQuestRunData(); assert(catalogs.size()==4); // shared immutable catalog, independent executors
      assert(CreateQuestRunExecutor(s.ai));
      auto first=CreateQuestRunExecutor(s.ai),second=CreateQuestRunExecutor(s.ai);
      assert(first && second && first.get()!=second.get());
      eligible.erase(7); assert(GetQuestRunBotGuids().empty() && !CreateQuestRunExecutor(s.ai));
      LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      eligible={6,7,8,9,10}; config.guid=6; LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      config.guid=0;
      for(auto bad : {"6:42,6:43", "6:0", "0:42", "-6:42", "6:42,", "6:42x", "6:42:43",
                       " 6:42", "6:42,7:43,8:42,9:44,10:45,11:46", "4294967296:42"}) {
        config.assignments=bad; LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      }
      assert(ParseQuestRoster("6:42").size()==1);
      eligible={1,2,3,4,5,6,7,8,9,10};
      config.assignments="1:42,2:42,3:42,4:42,5:42,6:42,7:42,8:42,9:42,10:42";
      LoadQuestRunConfig(); assert(IsQuestRunEnabled() && GetQuestRunBotGuids().size()==10);
      config.assignments+=",11:42"; eligible.insert(11);
      LoadQuestRunConfig(); assert(!IsQuestRunEnabled());
      std::string maxIds;
      for(uint32 i=0;i<10;++i) maxIds+=(i?",":"")+std::to_string(UINT32_MAX-i)+":4294967295";
      assert(maxIds.size()==219 && ParseQuestRoster(maxIds).size()==10);
    }
}
'''

source = mocks + body("BotLifeQuestHunt.h") + body("BotLifeQuestHunt.cpp") + body("BotLifeRouteClearance.h") + body("BotLifeRouteClearance.cpp") + body("BotLifeQuestTurnIn.cpp") + body("BotLifeQuestExecutor.cpp") + body("BotLifeQuestRun.cpp") + tests
with tempfile.TemporaryDirectory(prefix="loa-quest-run-") as directory:
    cpp = pathlib.Path(directory) / "test.cpp"
    binary = pathlib.Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([sys.argv[2], "-std=c++20", "-O1", "-g", "-UNDEBUG", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", "-I", str(module), "-I", str(root / "modules/mod_playerbots/src/AI"),
                    str(cpp), str(module / "BotLifeTravel.cpp"), str(module / "BotLifeQuestPlan.cpp"),
                    str(module / "BotLifeReadinessPolicy.cpp"), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print("BotLife full quest lifecycle, native hunt and turn-in gates passed")
