#!/usr/bin/env python3
"""Guard the optional, non-invasive first BotLife layer."""

import pathlib
import sys


root = pathlib.Path(sys.argv[1])
options = (root / "cmake/options.cmake").read_text()
modules_cmake = (root / "modules/CMakeLists.txt").read_text()
config = (root / "modules/mod_botlife/config/botlife.conf.dist").read_text()
config_cpp = (root / "modules/mod_playerbots/src/Utils/PlayerbotAIConfig.cpp").read_text()
ai = (root / "modules/mod_playerbots/src/AI/PlayerbotAI.cpp").read_text()
ai_header = (root / "modules/mod_playerbots/src/AI/PlayerbotAI.h").read_text()
extension = (root / "modules/mod_playerbots/src/AI/PlayerbotAIExtension.h").read_text()
module = (root / "modules/mod_botlife/src/mod_botlife.cpp").read_text()
header = (root / "modules/mod_botlife/src/BotLife.h").read_text()
types = (root / "modules/mod_botlife/src/BotLifeTypes.h").read_text()
implementation = (root / "modules/mod_botlife/src/BotLife.cpp").read_text()
config_implementation = (root / "modules/mod_botlife/src/BotLifeConfig.cpp").read_text()
death_recovery = (root / "modules/mod_botlife/src/BotLifeDeathRecovery.cpp").read_text()
activity = (root / "modules/mod_botlife/src/BotLifeActivity.cpp").read_text()
schedule = (root / "modules/mod_botlife/src/BotLifeSchedule.cpp").read_text()
schedule_header = (root / "modules/mod_botlife/src/BotLifeSchedule.h").read_text()
scheduled_quest = (root / "modules/mod_botlife/src/BotLifeScheduledQuest.cpp").read_text()
travel_test = (root / "modules/mod_botlife/src/BotLifeTravelTest.cpp").read_text()
queue = (root / "modules/mod_botlife/src/BotLifeQueue.cpp").read_text()
lfg_header = (root / "src/server/game/DungeonFinding/LFGMgr.h").read_text()
lfg_source = (root / "src/server/game/DungeonFinding/LFGMgr.cpp").read_text()

assert 'option(BOTLIFE          "Build optional BotLife layer for playerbots"                 0)' in options
assert 'list(REMOVE_ITEM VALID_MODULES "mod_botlife")' in modules_cmake
assert 'message(FATAL_ERROR "BOTLIFE requires PLAYERBOTS")' in modules_cmake
assert 'set(MODULES_LOADER_GENERATED "${CMAKE_CURRENT_BINARY_DIR}/ModulesLoader.cpp")' in modules_cmake
assert "execute_process(COMMAND ${CMAKE_COMMAND} -E copy_if_different" not in modules_cmake
assert "[botlife]" in config
assert "AiPlayerbot.BotLife.Enabled = 0" in config
assert "AiPlayerbot.BotLife.BotGuids =" in config
assert "AiPlayerbot.BotLife.Scheduler.Enabled = 0" in config
assert "AiPlayerbot.BotLife.Scheduler.QuestIds =" in config
assert "AiPlayerbot.BotLife.Scheduler.QuestLimit = 1" in config
assert "AiPlayerbot.BotLife.TravelTest.Enabled = 0" in config
assert "IsOnlyEligibleBot(botGuid)" in travel_test
assert "handler->GetSession()" in travel_test
assert "sPlayerbotAIConfig->randomBotAutologin" in travel_test
assert "IsInRandomAccountList" in travel_test
assert "_singleRunConsumed" in implementation
for forbidden in ("TeleportTo(", "SetInCombatWith(", "CombatStart(", "Attack(",
                  "AttackStart(", "KilledMonsterCredit(", "SummonCreature(", "CompleteQuest("):
    assert forbidden not in travel_test, f"Travel test bypasses native mechanics: {forbidden}"
assert 'GetBoolDefault("AiPlayerbot.BotLife.Enabled", false)' in config_implementation
assert 'GetStringDefault("AiPlayerbot.BotLife.BotGuids", "")' in config_implementation
assert 'GetBoolDefault("AiPlayerbot.BotLife.Scheduler.Enabled", false)' in config_implementation
assert "LifeSchedule" in implementation
assert "BotLife" not in config_cpp

assert "BotLife" not in ai
assert "BotLife" not in ai_header
assert "class PlayerbotAIExtension" in extension
assert "SuppressBaseNonCombatAction" in extension
assert "sPlayerbotAIExtensionRegistry->Register(&CreateBotLifeExtension)" in module
assert "BotLife::CreateScheduledExecutorFactory()" in module
assert "LoadScheduledQuestConfig" in module
assert "InitializeScheduledQuestData" in module

for activity in ("Free", "Quest", "Town", "Rest", "Leisure", "Walk", "Battleground", "Dungeon"):
    assert activity in types, activity
for result in ("Running", "Completed", "TemporarilyBlocked", "Failed"):
    assert result in types, result
for operation in ("Start", "Update", "Pause", "Resume", "Interrupt", "Finish", "Observe"):
    assert f" {operation}(" in header, operation

update = ai[ai.index("void PlayerbotAI::UpdateAIInternal"):ai.index("bool PlayerbotAI::DoSpecificAction")]
assert update.index("extension->Update(*this, elapsed)") < update.index("DoNextAction(minimal)")
assert "if (runBaseAI)" in update
assert "_currentState == BOT_STATE_NON_COMBAT" in update
assert "bot->IsAlive() && !bot->IsInCombat()" in update
early_update = ai[ai.index("void PlayerbotAI::UpdateAI("):ai.index("void PlayerbotAI::UpdateAIInternal")]
assert early_update.index("extension->Observe(*this)") < early_update.index("if (nextAICheckDelay")
teleport = ai[ai.index("void PlayerbotAI::HandleTeleportAck()"):ai.index("void PlayerbotAI::HandleBotOutgoingPacket")]
assert teleport.index("extension->Observe(*this)") < teleport.index("bot->GetMotionMaster()->Clear")
reset = ai[ai.index("void PlayerbotAI::Reset(bool full,"):ai.index("void PlayerbotAI::ResetStrategies")]
assert "extension->Reset(*this, reason)" in reset
assert "reason = PlayerbotAIResetReason::General" in ai_header
assert "virtual void Reset(PlayerbotAI& botAI, PlayerbotAIResetReason) { Reset(botAI); }" in extension
manager = (root / "modules/mod_playerbots/src/Manager/RandomPlayerbotMgr.cpp").read_text()
refresh = manager[manager.index("void RandomPlayerbotMgr::Refresh("):manager.index("bool RandomPlayerbotMgr::IsRandomBot(")]
assert refresh.index("bool const recoveringFromDeath = bot->isDead()") < refresh.index("bot->ResurrectPlayer(")
assert refresh.index("bot->ResurrectPlayer(") < refresh.index("botAI->Reset(false,")
assert "recoveringFromDeath && bot->IsAlive()" in refresh
assert "? PlayerbotAIResetReason::DeathRecoveryRefresh : PlayerbotAIResetReason::General" in refresh
destructor = ai[ai.index("PlayerbotAI::~PlayerbotAI()") : ai.index("uint32 PlayerbotAI::GetReactDelay")]
assert "extension->Reset(*this)" in destructor
assert "HasRealPlayerMaster()" in implementation
assert "IsEligible(" in implementation
assert "duration_ms={}" in implementation
assert "return PlayerbotAIExtensionResult::ContinueBaseAI" in implementation

for forbidden in (
    "TeleportTo(",
    "MovePoint(",
    "PathGenerator",
    "KilledMonsterCredit(",
    "CompleteQuest(",
    "RewardQuest(",
    "Attack(",
    "ResurrectPlayer(",
    "RepopAtGraveyard(",
    "BuildPlayerRepop(",
):
    assert forbidden not in implementation + activity + death_recovery, f"BotLife lifecycle scaffold became invasive: {forbidden}"

for forbidden in ("Player", "PlayerbotAI", "TeleportTo(", "MovePoint(", "CompleteQuest(", "RewardQuest("):
    assert forbidden not in schedule, f"BotLife scheduler policy gained world access: {forbidden}"
assert "durationJitterMs" in schedule
assert "questLimit" in schedule
assert "outingLimitMs" in schedule
assert "PreferenceFor" in schedule and "HistoryCapacity = 8" in schedule_header
assert "ChooseWeighted" in schedule and "RecentCount" in schedule
for key in ("AiPlayerbot.BotLife.Scheduler.Battleground.Enabled = 0",
            "AiPlayerbot.BotLife.Scheduler.Battleground.Duration = 600000",
            "AiPlayerbot.BotLife.Scheduler.Battleground.Cooldown = 600000",
            "AiPlayerbot.BotLife.Scheduler.Dungeon.Enabled = 0",
            "AiPlayerbot.BotLife.Scheduler.Dungeon.Duration = 600000",
            "AiPlayerbot.BotLife.Scheduler.Dungeon.Cooldown = 600000",
            "AiPlayerbot.BotLife.Scheduler.Leisure.Emote = 0"):
    assert key in config, key
config_impl_flat = " ".join(config_implementation.split())
for key in ('AiPlayerbot.BotLife.Scheduler.Battleground.Enabled',
            'AiPlayerbot.BotLife.Scheduler.Dungeon.Enabled',
            'AiPlayerbot.BotLife.Scheduler.Leisure.Emote',
            'AiPlayerbot.BotLife.Scheduler.Battleground.Duration',
            'AiPlayerbot.BotLife.Scheduler.Battleground.Cooldown',
            'AiPlayerbot.BotLife.Scheduler.Dungeon.Duration',
            'AiPlayerbot.BotLife.Scheduler.Dungeon.Cooldown'):
    assert f'"{key}"' in config_implementation, key
assert "CreateGroupQueueExecutor" in scheduled_quest
assert "IsGroupQueueActivity" in scheduled_quest
assert "GetScheduleSettings().leisureEmote" in scheduled_quest
assert "HandleBattlemasterJoinOpcode" in queue
assert "HandleBattleFieldPortOpcode" in queue
assert "JoinLfg" in queue and "UpdateProposal" in queue and "LeaveLfg" in queue
assert "RemovePlayerFromQueue" in queue
assert "GetProposalId" in queue and "GetProposalId(ObjectGuid guid) const" in lfg_header
assert "GetProposalId(ObjectGuid guid) const" in lfg_source
assert "AllowsTeleportTransition" in header and "AllowsTeleportTransition" in death_recovery
assert "bot->InBattleground() || bot->InArena() || bot->GetInstanceId() != 0" in implementation
for forbidden in ("TeleportTo(", "MovePoint(", "KilledMonsterCredit(", "CompleteQuest(",
                  "RewardQuest(", "Attack(", "AttackStart(", "SetInCombatWith(", "CastSpell("):
    assert forbidden not in queue, f"Queue executor bypasses native mechanics: {forbidden}"

assert "SelectScheduledQuest" in scheduled_quest
assert "MakeQuestExecutor" in scheduled_quest
assert "InterruptReason::BudgetExpired" in scheduled_quest
assert "catalogsByMap" in scheduled_quest
assert "LoadQuestPlanData(questId, true)" in scheduled_quest
assert "MaxScheduledQuestIds = 4096" in scheduled_quest
assert "autoDiscover" in scheduled_quest
assert "MaxPlanCacheEntries = 128" in scheduled_quest
assert "MaxMapIndexEntries = 512" in scheduled_quest
assert "QuickQuestAllowed" in scheduled_quest
assert "PlanMaxDistanceSquared" in scheduled_quest
assert "build outside the global cache lock" in scheduled_quest
assert "resolveCandidates" in (root / "modules/mod_botlife/src/BotLifeQuestPlan.cpp").read_text()
assert "QuestExecutionRejection(bot, _data, player)" in (root / "modules/mod_botlife/src/BotLifeQuestExecutor.cpp").read_text()
assert "AiPlayerbot.BotLife.Scheduler.MaxQuestDistance = 2000" in config
assert "AiPlayerbot.BotLife.Scheduler.DiscoveryRadius = 500" in config
assert "questMaxDistance" in (root / "modules/mod_botlife/src/BotLifeConfig.cpp").read_text()
assert "questDiscoveryRadius" in (root / "modules/mod_botlife/src/BotLifeConfig.cpp").read_text()
assert "TalkedToCreature" in scheduled_quest or "TalkedToCreature" in (root / "modules/mod_botlife/src/BotLifeQuestExecutor.cpp").read_text()
assert "GetQuestPackageItems" in (root / "modules/mod_botlife/src/BotLifeQuestTurnIn.cpp").read_text()
assert "QuestIds" in config and "Empty or \"*\"" in config
for forbidden in ("TeleportTo(", "CompleteQuest(", "RewardQuest(", "KilledMonsterCredit(", "SetHealth(", "SetPower("):
    assert forbidden not in scheduled_quest, f"Scheduled quest bypasses native mechanics: {forbidden}"

assert len(implementation.splitlines()) < 300, "BotLife.cpp is becoming a monolith; split the next executor"

assert refresh.index("bot->ResurrectPlayer(") < refresh.index("botAI->Reset(false,")
assert "RandomizeFirst(" in manager
assert "ScheduleRandomize(bot->GetGUID().GetCounter(), 62208000)" in manager
assert "zone.zone_type != 0" in manager
assert "void RandomTeleportForLevel(Player* bot)" in (root / "modules/mod_playerbots/src/Manager/RandomPlayerbotMgr.h").read_text()
print("BotLife optional layer contract passed")
