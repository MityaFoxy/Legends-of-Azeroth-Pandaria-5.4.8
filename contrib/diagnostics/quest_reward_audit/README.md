# Quest reward hook audit

Base stabilization `6b0fea7783c4010e8c13e5d65c0afc95f6ebebc2`; BotLife inspected at `97a2d6157204854a27f89722a90854388283ec23`. This is an audit and test plan, not an implementation of missing hooks or a claim that reward parity is complete.

## Current dispatch and ordering

`WorldSession::HandleQuestgiverChooseRewardOpcode` (`QuestHandler.cpp`) validates the questgiver, status and the reward-choice overload of `CanRewardQuest` before `Player::RewardQuest`. BotLife `BotLifeQuestTurnIn.cpp::TryTurnInQuest` additionally checks native non-choice eligibility, object availability, distance/visibility and quest status; it calls the same `RewardQuest` and does not dereference the questgiver after the call. Other direct callers and auto-reward paths require their own eligibility analysis; `RewardQuest` itself is not a documented universal duplicate-packet guard.

Within `RewardQuest` reward and persistence occur before the questgiver block. That block performs next-quest/menu work, invokes exactly one creature or gameobject **AI** `OnQuestReward`, then calls `ScriptMgr::OnQuestStatusChange` and `OnPlayerQuestRewarded`. Before that questgiver block, reward spell casts and quest/world updates can themselves invoke game callbacks; the raw questgiver has not been re-resolved afterward. Inside the block, auto-accept of the next quest may also run callbacks before the later `questGiver->GetGUID()` and AI dispatch. Whether these paths can invalidate the object must be checked; the lifetime fixture only deletes it inside the final AI callback. This describes source ordering, not verified behavior when callbacks alter player or world lifetime. `rg 'sScriptMgr->OnQuestReward\(' src/server modules` found no invocations of the older `ScriptMgr` creature/gameobject overloads on this base. Their existence and overrides are not proof they currently fire.

Live evidence on an isolated BotLife world with Eluna enabled: bot 98 turned in quest 14262 to NPC 35657, the reward was persisted (`rewarded=1`), and the logging-only creature reward callback was registered (READY marker) but produced zero markers. The NPC does not have a bound C++ scripted scene, so this verifies the missing Lua callback for that path, not C++ scene parity. The separate Eluna-off attempt could not reach the NPC and is not a paired reward comparison. Restoring a global legacy dispatch remains stopped until AI/script ordering, questgiver lifetime and Eluna-versus-C++ callback precedence are proven for creature and gameobject paths.

The old overloads (`ScriptMgr.cpp`, `CreatureScript` and `GameObjectScript`) call Eluna first. In `HookMgr.cpp`, `OnQuestReward` returns `false` when no binding exists and `true` after invoking a binding with zero returned values; the caller then suppresses the C++ script callback. This boolean describes dispatch handling, not a demonstrated reward veto. The Creature overload clears menus; the GameObject Eluna branch does not. The older C++ callback's boolean semantics still need historical call-site investigation before any restoration.

## Concrete competing callbacks

* `zone_the_veiled_stair.cpp:2171` changes player phase and calls `go->Delete()`; a subsequent raw questgiver dereference must not be assumed safe.
* `zone_teldrassil.cpp:64` checks `QUEST_STATUS_REWARDED` then despawns its creature, showing at least that callback expects post-reward state.
* `zone_silithus.cpp:120` summons Thunderaan; `zone_undercity.cpp:79` starts a song and summons NPCs; `blackrock_depths.cpp:1208` drives an instance scene; duplicate dispatch would duplicate side effects.
* `zone_durotar.cpp:675` changes credit for another quest; `zone_gilneas.cpp:1151` may resummon the hunter's pet. These are not replaceable by an AI-notification-only assumption.
* `icecrown_citadel.cpp:3540` includes a direct call to its own script method, distinct from the absent `sScriptMgr` dispatch. Blind global activation may duplicate this special case.
* Current AI overrides also exist, for example `zone_valley_of_the_four_winds.cpp:1013`; adding a second AI invocation would change already active behavior.

Line numbers refer to the base above. Exact DB script bindings, Eluna scripts, reentrancy, GUID re-resolution across map changes, and persistence after any callback must be checked on the test world.

## Required next test

Use a disposable server and instrument actual human and BotLife flows, including a creature and GO, once-only event counters, scripted despawn/deletion, retry and failed `CanRewardQuest`/full bags. Test Eluna on/off and both Lua binding present/absent to expose its C++ suppression rule. Capture money/items/quest status before and after and verify the scene once; include quest 14262. Decide callback order and safe GUID re-resolution based on observed old contract before wiring any shared dispatch. Keep normal native eligibility and BotLife's pointer-lifetime discipline. The source-level `quest_reward_dispatch_regression.py` does not exercise any of these scenarios.

## Additional finding: acceptance hooks dispatched twice on the audited base

On the same base, `Player::AddQuest` calls the legacy `sScriptMgr->OnQuestAccept` for creature, item, and gameobject questgivers. `Player::AddQuestAndCheckCompletion` calls `AddQuest` and then calls the same ScriptMgr overload again before the AI hook. BotLife calls this wrapper after checking native eligibility. The ordinary client accept handler instead calls `AddQuest` and later calls the ScriptMgr overload again before its AI hook. When a matching script/Lua binding exists, a single acceptance can therefore invoke that legacy callback twice; the AI callback is a separate path. Auto-accept paths also use the wrapper. This is established by source call ordering, not by a live two-event observation.

The source guard `quest_accept_double_dispatch_check.py` fails on the audited base and is registered as a regression after the fix. On an isolated BotLife server with Eluna enabled, native quest 25588 was accepted once by bot 1082 at NPC 40591, but the registered creature acceptance callback ran twice. This establishes the duplicate for that path; it does not establish client, item, gameobject or auto-accept runtime behavior.

The fix retains the first `ScriptMgr::OnQuestAccept` in `AddQuest`, removes the redundant caller-level invocations from both wrapper and packet handler, and retains the distinct AI hooks and item-consumption handling. This removes a second callback after completion checks, so scripts depending on that later invocation or changes to object lifetime remain compatibility risks. Validate the fixed live BotLife case, client, creature/gameobject/item, auto-accept, Lua on/off, and deletion/lifetime ordering before integrating this branch.

Live regression on a fresh isolated clone: the same bot 1082 accepted quest 25588 from NPC 40591 in one attempt, saved quest status 3, and emitted exactly one Eluna acceptance marker (two on the unfixed build). The server exited normally. This result covers that creature/BotLife/Eluna path only; it does not establish client, item, gameobject, or lifetime safety.

Concrete bound test-world example: `creature_template` entry 35378 has ScriptName `npc_lorna_crowley_basement`, and `creature_queststarter` links it to quest 14204 (`QUEST_FROM_THE_SHADOWS`). Its `zone_gilneas.cpp:1138` legacy accept callback casts a mastiff summon and starts dialogue (and may temporarily unsummon a hunter pet). Two dispatches can therefore cause visible duplicate side effects, although this particular script has not been observed live. Test separately in the correct starting-zone phase with a disposable character; do not force quest state or skip the native start sequence.
