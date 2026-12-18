---
description: Rank every legal support for a skill with PoB deltas and capacity checks
argument-hint: "<skill> [dps|boss|clear|aoe] [build]"
---
Find the best supports for a skill. Arguments: $ARGUMENTS
(skill first, then optional goal - default dps - and build - default `POE2_CHARACTER`).

1. Run `poe2 best-support <build> "<skill>" --goal <goal>`. It enumerates every support PoB allows on the skill
   (PoB's own compatibility check), scores each in PoB, scores each socketed support by removing it,
   and checks attribute capacity (1 support per 5 of its attribute). Takes ~1 min. Use `--json` for detail,
   `--max-tier N` if Jack can't cut higher tiers yet (campaign), `--lineage` to include lineage supports.
2. Check the `config` line and warnings. If a conditional support you'd expect to matter shows 0 (Momentum etc.),
   rerun with the condition enabled via `poe2 apply`/`whatif "config <var> = true"` and report both.
3. Report: verdict (keep / swap X for Y), then a table of the top 5 candidates with DPS %, AoE, mana delta,
   capacity fit, and the current supports' values. A swap is worth it only if the candidate beats the weakest
   current support.
4. Caveats to state when they apply: Aftershock and other un-modelled effects score 0 (kb/mechanics.md),
   Ambrosia-style resource supports are upper bounds, socket count of the skill gem is an in-game check.
5. Optionally compare with poe.ninja meta for the skill (`poe2 meta --skill <skill>`).
