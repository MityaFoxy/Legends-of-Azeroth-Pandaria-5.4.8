# Quest reward hook audit

Base stabilization `6b0fea7783c4010e8c13e5d65c0afc95f6ebebc2`; BotLife inspected at `97a2d6157204854a27f89722a90854388283ec23`. This is an audit and test plan, not an implementation of missing hooks or a claim that reward parity is complete.

## Current dispatch and ordering

`WorldSession::HandleQuestgiverChooseRewardOpcode` (`QuestHandler.cpp`) validates the questgiver, status and the reward-choice overload of `CanRewardQuest` before `Player::RewardQuest`. BotLife `BotLifeQuestTurnIn.cpp::TryTurnInQuest` additionally checks native non-choice eligibility, object availability, distance/visibility and quest status; it calls the same `RewardQuest` and does not dereference the questgiver after the call. Other direct callers and auto-reward paths require their own eligibility analysis; `RewardQuest` itself is not a documented universal duplicate-packet guard.

Within `RewardQuest` reward and persistence occur before the questgiver block. That block performs next-quest/menu work, invokes exactly one creature or gameobject **AI** `OnQuestReward`, then calls `ScriptMgr::OnQuestStatusChange` and `OnPlayerQuestRewarded`. Before that questgiver block, reward spell casts and quest/world updates can themselves invoke game callbacks; the raw questgiver has not been re-resolved afterward. Inside the block, auto-accept of the next quest may also run callbacks before the later `questGiver->GetGUID()` and AI dispatch. Whether these paths can invalidate the object must be checked; the lifetime fixture only deletes it inside the final AI callback. This describes source ordering, not verified behavior when callbacks alter player or world lifetime. `rg 'sScriptMgr->OnQuestReward\(' src/server modules` found no invocations of the older `ScriptMgr` creature/gameobject overloads on this base. Their existence and overrides are not proof they currently fire.

Live evidence on an isolated BotLife world with Eluna enabled: bot 98 turned in quest 14262 to NPC 35657, the reward was persisted (`rewarded=1`), and the logging-only creature reward callback was registered (READY marker) but produced zero markers. The NPC does not have a bound C++ scripted scene, so this verifies the missing Lua callback for that path, not C++ scene parity. The separate Eluna-off attempt could not reach the NPC and is not a paired reward comparison. Restoring a global legacy dispatch remains stopped until AI/script ordering, questgiver lifetime and Eluna-versus-C++ callback precedence are proven for creature and gameobject paths.

GUID lookup alone is not a sufficient deletion guard here: `GameObject::Delete` queues removal, `Map::AddObjectToRemoveList` sets `IsDestroyedObject()` and cleans references, and `Map::GetGameObject` reads the object store until removal is processed. `ObjectAccessor::GetCreature(player, guid)` also consults the player's current map, which a callback may have changed. A possible compatible adapter must capture map/instance identity and GUID before callbacks, re-resolve in the intended map, and reject removed, non-world or destroyed objects before further calls. Even then, whether a skipped callback after despawn is acceptable, whether the map itself remains valid, and how to preserve script ordering and exactly-once semantics require explicit tests and a contract decision; no adapter is enabled by this audit.

The old overloads (`ScriptMgr.cpp`, `CreatureScript` and `GameObjectScript`) call Eluna first. In `HookMgr.cpp`, `OnQuestReward` returns `false` when no binding exists and `true` after invoking a binding with zero returned values; the caller then suppresses the C++ script callback. This boolean describes dispatch handling, not a demonstrated reward veto. The Creature overload clears menus; the GameObject Eluna branch does not. The older C++ callback's boolean semantics still need historical call-site investigation before any restoration.

## Concrete competing callbacks

* `zone_the_veiled_stair.cpp:2171` changes player phase and calls `go->Delete()`; a subsequent raw questgiver dereference must not be assumed safe.
* `zone_teldrassil.cpp:64` checks `QUEST_STATUS_REWARDED` then despawns its creature, showing at least that callback expects post-reward state.
* `zone_silithus.cpp:120` summons Thunderaan; `zone_undercity.cpp:79` starts a song and summons NPCs; `blackrock_depths.cpp:1208` drives an instance scene; duplicate dispatch would duplicate side effects.
* `zone_durotar.cpp:675` changes credit for another quest; `zone_gilneas.cpp:1151` may resummon the hunter's pet. These are not replaceable by an AI-notification-only assumption.
* `icecrown_citadel.cpp:3540` includes a direct call to its own script method, distinct from the absent `sScriptMgr` dispatch. In the disposable world quest 24545 has `RewardSpell=70366`; the local `SpellEffect.dbc` associates that spell with effect 3 (dummy) and target 38 (`TARGET_UNIT_NEARBY_ENTRY`). `npc_icc_unsealed_chest_questgiver`, bound to creature 37120 in that world, invokes its own reward callback for dummy spell 70366. This is a concrete potential duplicate if a global legacy dispatch is added; successful target resolution and the in-game sequence have not been demonstrated. The queried world has no creature questender row for 24545, so these data alone do not establish an executable double scene.
* Current AI overrides also exist, for example `zone_valley_of_the_four_winds.cpp:1013`; adding a second AI invocation would change already active behavior.

Line numbers refer to the base above. Exact DB script bindings, Eluna scripts, reentrancy, GUID re-resolution across map changes, and persistence after any callback must be checked on the test world.

## Required next test

Use a disposable server and instrument actual human and BotLife flows, including a creature and GO, once-only event counters, scripted despawn/deletion, retry and failed `CanRewardQuest`/full bags. Test Eluna on/off and both Lua binding present/absent to expose its C++ suppression rule. Capture money/items/quest status before and after and verify the scene once; include quest 14262. Decide callback order and safe GUID re-resolution based on observed old contract before wiring any shared dispatch. Keep normal native eligibility and BotLife's pointer-lifetime discipline. The source-level `quest_reward_dispatch_regression.py` does not exercise any of these scenarios.

### Client eligibility guard

The client choose-reward handler checked questgiver and status, then called only the reward-choice/inventory overload of `CanRewardQuest`; that overload does not check `GetQuestRewardStatus`, required objective resources or period limits. `IsTurnIn()` permits the handler's status condition to pass without `QUEST_STATUS_COMPLETE`, including a non-repeatable quest already marked rewarded. The handler now checks the general overload as well as the inventory overload before mutation, matching BotLife's existing two checks. The ASan/UBSan extraction test fails on the old branch when general eligibility is false and passes for refusal, full inventory and success after the change. It uses mocked eligibility outcomes and does not replace real client packet, repeatable/daily reset, quest resources, full-bag or replay tests.

## Additional finding: acceptance hooks dispatched twice on the audited base

On the same base, `Player::AddQuest` calls the legacy `sScriptMgr->OnQuestAccept` for creature, item, and gameobject questgivers. `Player::AddQuestAndCheckCompletion` calls `AddQuest` and then calls the same ScriptMgr overload again before the AI hook. BotLife calls this wrapper after checking native eligibility. The ordinary client accept handler instead calls `AddQuest` and later calls the ScriptMgr overload again before its AI hook. When a matching script/Lua binding exists, a single acceptance can therefore invoke that legacy callback twice; the AI callback is a separate path. Auto-accept paths also use the wrapper. This is established by source call ordering, not by a live two-event observation.

The source guard `quest_accept_double_dispatch_check.py` fails on the audited base and is registered as a regression after the fix. On an isolated BotLife server with Eluna enabled, native quest 25588 was accepted once by bot 1082 at NPC 40591, but the registered creature acceptance callback ran twice. This establishes the duplicate for that path; it does not establish client, item, gameobject or auto-accept runtime behavior.

The fix retains the first `ScriptMgr::OnQuestAccept` in `AddQuest`, removes the redundant caller-level invocations from both wrapper and packet handler, and retains the distinct AI hooks and item-consumption handling. This removes a second callback after completion checks, so scripts depending on that later invocation or changes to object lifetime remain compatibility risks. Validate the fixed live BotLife case, client, creature/gameobject/item, auto-accept, Lua on/off, and deletion/lifetime ordering before integrating this branch.

Live regression on a fresh isolated clone: the same bot 1082 accepted quest 25588 from NPC 40591 in one attempt, saved quest status 3, and emitted exactly one Eluna acceptance marker (two on the unfixed build). The server exited normally. This result covers that creature/BotLife/Eluna path only; it does not establish client, item, gameobject, or lifetime safety.

Concrete bound test-world example: `creature_template` entry 35378 has ScriptName `npc_lorna_crowley_basement`, and `creature_queststarter` links it to quest 14204 (`QUEST_FROM_THE_SHADOWS`). Its `zone_gilneas.cpp:1138` legacy accept callback casts a mastiff summon and starts dialogue (and may temporarily unsummon a hunter pet). Two dispatches can therefore cause visible duplicate side effects, although this particular script has not been observed live. Test separately in the correct starting-zone phase with a disposable character; do not force quest state or skip the native start sequence.

## Historical contract recovered from the pre-refactor tree

The local parent of commit `549f47c1` establishes the old *client packet* order. In that revision `Player::RewardQuest` performed reward mutation and then `OnQuestStatusChange` / `OnPlayerQuestRewarded`. After it returned, `HandleQuestgiverChooseRewardOpcode` called `ScriptMgr::OnQuestReward` for the creature or gameobject. Only when that call returned false did the handler offer/auto-accept the next quest and call the questgiver AI. In this context `true` meant **the script handled the post-reward interaction**: it suppressed the default next-quest and AI path, not the already-applied reward. A creatureless self turn-in followed the default branch. These are historical client-path semantics; they are not evidence that direct BotLife/other `RewardQuest` callers formerly received the same callbacks.

The local commit `549f47c1` moved the next-quest and AI work inside `Player::RewardQuest`, before the status-change and player-rewarded hooks, while removing the old ScriptMgr call. Thus restoring the legacy call is not merely adding a missing notification: calling it before AI but after status hooks changes the present order; calling it after AI cannot preserve its old handled/suppression behavior. In both cases, callbacks may move the player or remove the questgiver. `go_wrathion_jewel_chest` (`zone_the_veiled_stair.cpp`) deletes its GO and returns true, a concrete example where honoring that return avoids a further default AI call on a removed object. `npc_lady_sylvanas_windrunner` (`zone_undercity.cpp`) also returns true and starts a scene for its quest. The Eluna hook's true result indicates a binding was found; it suppresses the C++ legacy callback inside ScriptMgr and historically also suppressed the client's default AI/next-quest path.

To reproduce source evidence without relying on this summary:

```
git show '549f47c1^:src/server/game/Handlers/QuestHandler.cpp'  # choose-reward handler
git show '549f47c1^:src/server/game/Entities/Player/Player.cpp' # RewardQuest
git show 549f47c1 -- src/server/game/Handlers/QuestHandler.cpp src/server/game/Entities/Player/Player.cpp
```

A safe shared adapter still needs a tested policy for the existing status/AI order, lifetime and invalidation between callbacks, reentrancy, and the Eluna-versus-C++ dispatch rule. The change remains behind the plan's stop gate. Do not infer live behavior from the historical source or enable a second dispatcher on that basis alone.

## Invalid currency before reward mutation

`ObjectMgr::LoadQuests` logs an unknown reward-currency ID but leaves the ID in the template, setting only its amount to zero. Before commit `dfc5eb09`, `CanRewardQuest` accepted this template, and `RewardQuest` encountered the missing DBC entry only after objective consumption, item rewards and possibly earlier currency awards. Its early return also occurred after delayed teleport was enabled. Direct script callers can bypass normal eligibility. The new shared preflight rejects an unknown nonzero ID in both methods, before mutation or delayed-teleport state; valid currency and no-currency rewards stay on the original path. `quest_reward_currency_regression.py` exercises the actual preflight and real currency loop in a mocked reward context: eligibility and direct-call tests each fail on the prior source and pass after the fix, including valid/high-precision and empty currency arrays. The surrounding mutations are representative mocks, not a real server transaction test.

The disposable world `loa_plan_test_runtime_world_20261131` contained 1161 quest templates with at least one nonzero reward currency; comparison against IDs from local `CurrencyTypes.dbc` found zero invalid templates. That result is limited to this clone and DBC. `Player.cpp` compiled with validation Debug flags and PCH; this is a compilation check, not a full PR-02 server rebuild or an in-game malformed-currency test.

## Reproducible probe: auto-accept while questgiver is pending removal

`next_accept_lifetime_probe.py` extracts the actual `AddQuestAndCheckCompletion` body and the questgiver/status portion of `RewardQuest`, compiling them with lightweight types under ASan/UBSan. Its modeled `AddQuest` callback can mark a creature or gameobject pending removal while leaving its memory allocated, resembling the distinction in `Map::AddObjectToRemoveList` (destroyed flag and deferred processing). With no removal, both paths complete without invalid accesses. With simulated removal, the current code subsequently reads the object's type during auto-accept, calls its accept AI, reads its GUID, sends next-quest details, and calls its reward AI. The probe exits 1 on this finding, so it is deliberately not a passing CTest regression and is intended to turn green once a safe policy is implemented.

Run from this worktree:

```
python3 contrib/diagnostics/quest_reward_audit/next_accept_lifetime_probe.py . clang++
```

On the audited tree both object types report `gettype=1 guid=1 accept=1 reward=1 details=1` after simulated removal and exit 1. This proves the extracted control flow under the model; it does **not** prove an existing server script actually performs that removal during auto-accept, or that actual memory has already been freed. Lua exposes `Creature:DespawnOrUnsummon`; a temporary summon's immediate `UnSummon` queues removal and marks it destroyed, while normal creatures take `ForcedDespawn`, so the two must not be conflated. The observed callback ordering strengthens the existing stop gate, but does not establish that adding a raw-pointer destroyed check is sufficient: a callback could change maps or lifetime in other ways. Actual server tests and re-resolution policy are still required.
