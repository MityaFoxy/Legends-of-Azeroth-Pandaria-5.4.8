# Item-instance scoring research (not production)

Base: BotLife `97a2d6157204854a27f89722a90854388283ec23`. Donor examples: Nordzon `1965b25880edeb4803952f6947aa13a5cea5077a` and `3fbcaeae65d52ceb531452881991c0612004455d`. Their ARPG system and their StatsWeightCalculator, EquipAction and ItemUsageValue classes are absent here; none of the donor mechanics is proposed for import.

## Current code map

* `modules/mod_playerbots/src/AI/PlayerbotAI.cpp`, `_fillGearScoreData`: a real Item supplies its template; score comes from template ItemLevel, quality multiplier (only mixed score), inventory type and max aggregation by slot. `GetMixedGearScore` traverses gear and optionally bags/bank. `EstimatedLifetimeValue.cpp` consumes the aggregate: it is not evidence of equip or loot-roll decisions.
* `Factory/BotFactory.cpp`, `CanEquipUnseenItem`: constructs and deletes a temporary item to check equip eligibility, not to score instance stats. `CanEquipItem` applies template eligibility restrictions.
* `strategy/ItemVisitors.cpp`, `FindItemUsageVisitor::Accept`: requests an `item usage` value by template ID; a corresponding implementation/registration is not found by repository filename or text search. `PlayerbotAI::CanEquipItem` is a custom equip eligibility implementation.
* Native loot voting and vote masks are in `src/server/game/Groups/Group.cpp` and `Handlers/GroupHandler.cpp`. No bot-specific Need/Greed decision implementation was found by searches for roll symbols in the two modules; the config comment alone is not proof of a working path. Trace packets and registration in a running server before selecting an integration point.

The audited base contains a separate baseline defect: `INVTYPE_HANDS` updates `EQUIPMENT_SLOT_HEAD`, leaving the hand slot unchanged. The independently prepared branch `fix/playerbot-hands-gearscore` fixes this in `4307a52d` and tests the real extracted aggregation with head and gloves in both orders, usability, weighting, rings and two-handed weapons. This is a correction to existing template scoring, not an item-instance provider or an equip/roll implementation. Feature-off parity for any future provider must be measured against the actual chosen integration base, explicitly distinguishing the original baseline from a base that includes that correction.

## Candidate design, not an implementation proposal ready to merge

Keep the exact existing algorithm and return value on the disabled path; compile-time elision or a proven fast branch must be measured in the actual target. Opt-in provider receives bot/spec, template, optional actual candidate item, currently equipped item and provenance (inventory, preview or unmaterialized loot); no provider retains pointers beyond the call. Unknown future loot stats remain unknown, never fabricated. Deterministic ordered providers return finite signed deltas; reject invalid values and define overflow and tie behavior before production use. Do not share a template-ID-only cache between instances. First version should avoid caching and allocations in the hot path; a future cache needs item identity and generation, item mutation/deletion/reload, bot spec/equipment, provider configuration and provenance in the key or explicit invalidation. Confirm source-of-truth and equip/roll semantics independently before any integration.

## Model and limitations

`prototype.cpp` is a standalone synthetic double-valued model. It tests disabled, null provider, nonfinite delta, positive/negative bonuses, two instances of one modeled template, missing candidate and a newly supplied instance after reload. It does not exercise actual server scoring, item lifecycle or roll decisions, and the modeled feature-off assertion is not proof of feature-off parity with production. There is deliberately no cache or runtime registration. The 100/500 labels multiply synthetic calls only; they do not instantiate bots or measure world update latency. Timing is sensitive to compiler optimization, CPU load and the volatile checksum. Real item/equip/roll parity, cache invalidation and game-scale performance remain blocked on a concrete production call path and server fixture.

Build/run from repository root: `c++ -std=c++17 -O2 -Wall -Wextra -pedantic contrib/research/item_instance_scoring/prototype.cpp -o /tmp/loa-item-score-prototype && /tmp/loa-item-score-prototype`.

2026-11-28, GCC 15.2, `-O2`, shared host concurrent with a Debug build: assertions PASS; one illustrative run reported disabled/enabled 10.83/4.10 ns per synthetic call at 100 labels and 4.86/5.35 ns at 500 labels. Noise and order effects dominate; these numbers cannot establish production overhead or the actual cost at 100/500 online bots.
