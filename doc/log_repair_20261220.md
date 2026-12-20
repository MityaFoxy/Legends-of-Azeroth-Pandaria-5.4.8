# Log repair: addon auras and random item properties

## Changes

- Both addon loaders append only validated aura IDs. Invalid/rejected tokens no longer leave zero-filled slots; lists longer than 255 entries no longer wrap an 8-bit index.
- Restore missing Property group 456 for items 14096/14109 without altering the independent Suffix group. The 29 reference weights from local `world_ref_skyfire_20261105` total 102.42 and are proportionally normalized to 100. Existing Property groups are preserved.
- A zero enchantment-selection result no longer causes a secondary DBC lookup/error for ID 0. The original missing-group diagnostic remains.
- Lua item links read MoP's scalar `nameSuffix` string, rather than interpreting a character as a pointer array. The original code crashed at address 0x6f in the runtime test and in the regression control.
- Include the previously prepared exact-token cleanup of incompatible aura IDs 421177/421175. Apply this alongside the property migration to clean affected world data.

## Verification

Full CMake worldserver build with ASan/UBSan succeeded at b4dda4d1. Tests: addon aura filtering, Lua item-link suffix selection (nine locale indices, positive/negative/missing properties, null/empty strings), navigation recovery, native BotLife quest reading. The prior item-link implementation fails the same regression.

SQL checks: all 29 properties exist in the installed DBC; repeated application yields 29 Property entries summing to approximately 100 (FLOAT precision), and preserves six Suffix entries. A custom changed weight remains unchanged on reapplication. Aura cleanup applied twice removes both invalid tokens from both addon tables in the test world.

An isolated four-minute runtime observation used Chrica (74) and Jasond (81) concurrently. Each received items 14096 and 14109 through native AddItem. Persisted properties were respectively 1015/1013 and 1841/757. Both spawned creature 66292 with deliberately invalid addon aura input; no runtime `wrong spell 0` occurred. No ASan/UBSan findings; shutdown exit 0, neither bot left online. Original source positions remained unchanged.

## Navigation findings and limits

The supplied Stormwind partial-route diagnostic was reproduced on both bots: requested Z 71.62354 versus navmesh endpoint Z 70.42055, a difference of 1.2029953. The available partial path was executed, and both bots continued wandering: maximum displacement from their initial positions was 29.97 and 40.68 yards. This warning is not evidence that the bot stopped. `alternative-route` is the successful alternate-path outcome; its reason describes why the primary path was rejected. Safety thresholds and diagnostics were not weakened. These observations do not certify every route/map or resolve the separate PR-03 return-route failure.

Runtime evidence: `loa-plan-runs/log-repair-20261220/verified.json`, logs and negative-control `first/`; build proof: `loa-plan-runs/pr03-post-pr02-20261205/build-repair-20261220/identity.json` in the workspace.

This repair is locally verified. Production deployment, application of the two SQL migrations to production, and PR-03 closure are separate actions; production was not changed during verification.
