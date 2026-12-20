# Elevator follower compatibility blocker

Base `6b0fea7783c4010e8c13e5d65c0afc95f6ebebc2`, donor commits `71ba80905cf74cdfa13cdf2d06c20c905fc75316` and `4cc7a680c2bbbdf72747078d02e4d0c208a1cde4`.

`WorldObject::AddToTransportIfNeeded` (`src/server/game/Entities/Object/Object.cpp:3969`) admits objects without a bounds check if display geometry is missing or zero. Existing callers include newly loaded pets. This fallback is incompatible with automatically boarding followers: a follower below an elevator might attach through a floor. `Transport::AddPassenger` (`Transport.cpp:552`) sets membership/GUID and unit pathfinding state; `RemovePassenger` (`:573`) also stops a transport spline before clearing the transport pointer. A new follower transition must preserve this order, relative coordinates and passenger ownership. `FollowMovementGenerator::Update` (`MovementGenerators/FollowMovementGenerator.cpp:71`) has no opt-in switch or same-elevator repath rule. BotLife players must not be treated as owner creatures.

Proposed compatible adaptation: add a distinct, explicitly opted-in type-11 creature transition; require trustworthy nonzero local display bounds plus same-map proximity and vertical evidence, fail closed on missing geometry, finish world-frame spline before attach and preserve transport-frame finalization on detach. Never change generic AddToTransportIfNeeded fallback globally as part of this fix; verify geometry and passenger order on a disposable test server first. Distinguish owner moving on deck from platform motion when avoiding repath. Explicitly handle owner loss, death, map unload and teleport; ships and independent playerbots remain outside scope.

This was the initial blocker audit; implementation and verification are recorded below (2026-12-21).

## Test data check

Read-only query of the isolated test world found 88 distinct type-11 templates with 134 spawns. Type 11 alone includes entries named as gates and structures, not just rideable elevator floors. The local `GameObjectDisplayInfo.dbc` has WDBC header 8006 rows, 21 fields, record size 84; floats 12–17 are the display bounds used by this core. Examples: display 360 (Mesa Elevator) has z bounds -2.652..12.442; display 7452 (VR Elevator Lift02) has -190.601..100.707; display 7491 (VR Elevator Pulley01) has -205.471..85.838; display 7793 (Nexus Elevator BaseStructure) has all-zero bounds. Thus even a present and nonzero display box may cover multiple floors: box containment alone cannot establish that a follower is on the deck. Combined with existing missing-box fallback, this concretely rules out direct automatic attachment based only on type/bounds.

Next design should additionally verify actual deck support and floor proximity against the native collision/map representation and reproduce synchronization in a real elevator fixture; if support cannot be established, fail closed. These observations concern this test DB and local DBC only; client data build identity and any other deployment remain unverified.


## Implementation and verification (2026-12-21)

Changed only the explicitly opted-in player-follower path; the generic
`WorldObject::AddToTransportIfNeeded` fallback is untouched and still used only
by its existing callers.

- `Transport` now requires a real type-11 transport, nonzero valid
  `GameObjectDisplayInfo` bounds, same-map proximity, vertical proximity, and
  actual deck support. `HasDeckSupport` casts a vertical ray against the
  transport's own `GameObjectModel` (no model/disabled/miss fails closed), so a
  tall display box cannot attach a follower through a floor. Missing or zero
  bounds fail closed in `HasUsableDisplayBounds`/`IsInsideFollowerBounds`.
- `Transport::SwitchFollowerTransport` accepts only type-11 elevators, finishes
  any running spline in its current frame with `StopMoving()` before detaching,
  calls `Transport::AddPassenger`/`CalculatePassengerOffset` on attach,
  preserves `IGNORE_PATHFINDING` for templates requesting it, and sends a
  zero-length spline after the frame change so the client learns the new
  transport GUID/offset (or its removal). Ships/zeppelins (type 15) and static
  passengers are never managed by this path.
- `FollowMovementGenerator::Update` syncs an eligible player-owned follower
  (pet, guardian/minion, charmed creature, player-created summon; excludes
  possessed/vehicle/vehicle passengers and Playerbot owners) to the owner's
  elevator only when geometry and deck support pass. When both are on the same
  elevator, repath compares the owner's transport-local position instead of its
  world position, so riding the lift does not relaunch the follower spline on
  every tick.
- `Creature::Update` calls `Transport::UpdateFollowerOnElevator` for passengers
  on lifts. It detaches a player-owned follower that leaves the leave bounds
  (2 yd slack), dies, loses its owner, or whose owner is teleported/map-changed;
  a follower on stay remains aboard while its owner leaves normally, and a
  follower with its owner in a vehicle is left untouched.
- `contrib/diagnostics/sanitizer_regression/elevator_follower_regression.py`
  extracts the real helper/method bodies and exercises them under ASan/UBSan:
  valid board, missing/zero bounds, no model/disabled/miss, multi-floor display
  box with follower below deck, 2D/Z distance limits, dead/possessed/vehicle/
  vehicle-passenger/bot/non-follower cases, attach/detach event ordering and
  `IGNORE_PATHFINDING` restoration, invalid target preservation, off-bound
  detach, owner loss/death/teleport/map change, stay behavior, static
  passengers, ships, multi-follower independence, sync helper, and same-elevator
  local-frame repath vs ship world-frame repath. It also asserts the
  `Creature::Update` wiring. Registered in the sanitizer regression CMake file.

Live disposable-server/client check (`loa-plan-runs/pr05-elevator-20261221`):
on real 5.4.8 ruRU client with validation Release binary
`/home/user/wow-mop-build/loa-plan-build-pr05/src/server/worldserver/worldserver`
SHA-256 `867156cbe83725a2451534efb30b44fb0e0af8bd27b88efb8fd34df563845c19`
(compiled from this branch; incremental copied build tree, not production):

- Orgrimmar elevator 206608 (`Elevator`, display 9542, real GeoBox and
  `GameObjectModels.dtree` model): player already had Boar out on the bottom
  landing; after boarding, the follower transition log shows
  `Boar (GUID 2) transport switch 0 -> 57 at (1704.78, -4261.96, 34.838177)`.
  Both rode up together; at the top (`z = 101.29221`) the player walked off
  onto the landing and the follower log shows `switch 57 -> 0`. Screenshots
  `run/f1-board-pet.jpg`, `run/f2-top-on-car.jpg`, `run/f3-exited-top.jpg`.
  The next ride repeated boarding (`GUID 5`, `0 -> 57` at `z = 35.279522`), and
  `.tele Durotar` from the ride left the pet healthy beside the player in
  Durotar (`run/f6-boarded-again.jpg`, `run/f7-after-teleport-passenger.jpg`);
  the existing teleport pet-unsummon path removed the passenger before the
  explicit owner-teleport drop was needed. Full logs and SHA are in
  `run/evidence/`; server console recorded `server shutdown 0`.

Limitations: this live run verifies real client boarding, riding, top exit and
pet continuity; one-floor-below, edge, ship/vehicle/bot/static-passenger,
owner teleport while still aboard, owner death, and multi-follower cases are
covered by the extracted ASan/UBSan regression (not separate live scenarios).
Path-query/world-update performance benchmark and a full clean-from-scratch
build/soak were not run; validation worlds/clients remain disposable test data.
