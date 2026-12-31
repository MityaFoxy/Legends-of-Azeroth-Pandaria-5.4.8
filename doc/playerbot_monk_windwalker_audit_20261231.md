# Playerbot Monk audit: Windwalker spell availability (2026-12-31)

Target: original MoP 5.4.8, current branch. Read-only inspection; no gameplay changes.

## Method

- Isolated test server on `loa_plan_test_runtime_*_2026123001`, release `worldserver` from
  `1548431d`, `AiPlayerbot.SpellDiagnostics=1`, console `npcbot spellcheck <guid> <spell>`.
- Bots were logged in through the ordinary `botlife-test-login` path; no spells were taught,
  no targets changed and no casts were performed by the inspection command.

## Findings

| GUID | Level | Spec | Jab 100780 | Blackout Kick 100784 | Rising Sun Kick 107428 | Tiger Palm 100787 |
| --- | --- | --- | --- | --- | --- | --- |
| 37 | 90 | **270 = Mistweaver** | known | known | **not known** | known |
| 59 | 80 | 269 = Windwalker | known | known | known | known |
| 213 | 90 | 269 = Windwalker | known | known | known | known |

`npcbot spellcheck` resolved the same IDs for the known spells; both Windwalker bots had a
weapon equipped (subclass 13 and 10 respectively).

## Correction to the 2026-11-08 action audit

The earlier audit labelled GUID 37 and 70 as Windwalker. The current character data shows
GUID 37 as spec 270, which is **Mistweaver**, not Windwalker (`SPEC_MONK_WINDWALKER = 269`).
A Mistweaver not knowing Rising Sun Kick is expected. The old `NO_POWER`/`USELESS` observations
therefore cannot be used as evidence of a Windwalker resource defect without re-checking the
spec and the actual cast result.

## What is still open

`spellcheck` proves spell availability, not castability or resource flow. `PlayerbotAI::CanCastSpell`
uses `TRIGGERED_IGNORE_POWER_AND_REAGENT_COST`, so it cannot explain a runtime `NO_POWER`.
The remaining check is a controlled combat trace for a known Windwalker bot (for example GUID 59
or 213) that records:

- the resolved spell ID at execution;
- `Spell::CheckCast` / `prepare` result for Jab, Blackout Kick and Rising Sun Kick;
- energy and chi before and after each attempt;
- weapon and target state.

Only after that should the Windwalker rotation or resource handling be changed. The current
strategy actions are ordinary `CastMeleeSpellAction` instances and should not be replaced
 wholesale.

Artifacts: `loa-plan-runs/monk-audit-20261231/` (isolated config, console log).
