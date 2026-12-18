---
description: Full build audit - verdict first, ranked quick wins with PoB deltas
argument-hint: "[build] [focus: campaign|mapping|bossing]"
---
Audit the build. Arguments: $ARGUMENTS (default build: `POE2_CHARACTER` from `.env`, latest snapshot).
Follow CLAUDE.md: verdict first, every number from `poe2` output or the KB, estimates labelled.

Gather (run, don't guess):
- `poe2 calc <build>` (JSON) - check `config` and `warnings` first and state which config the numbers assume.
- `poe2 best-support <build> <main skill>` for the main skill (and `--goal clear` for the clear skill if different).
- `poe2 meta --ascendancy <asc> --skill <main skill>` - if exit 2, read the printed poe.ninja URL in the
  browser (human pace, one page), run `tools/poe_ninja_extract.js`, pipe to `poe2 meta save ...`, then show it.
- `poe2 guides "<Ascendancy> <Skill>"` - if exit 2, run /guides first.
- `kb/mechanics.md` for anything that looks like an anti-synergy.

Write the report in this order:
1. **Verdict** (2-3 lines): is the build on track for its stage, and the single biggest problem.
2. **Quick wins, ranked** by gain per effort: each with the exact `poe2 whatif` change you ran and its delta
   (DPS %, EHP, resists). Only list what you actually computed.
3. **Supports table** per active skill: socketed supports, what each adds (from `best-support` "current"),
   best replacement and its delta, capacity check (Str/Dex/Int free). Flag 0-value supports and say why
   (conditional, not modelled such as Aftershock, or genuinely useless).
4. **Anti-synergies**: family supersede, "use yourself" on triggered skills, Embitter vs gain-as-fire, Fist of War vs
   Ancestral Empowerment overlap, etc. Cite kb/mechanics.md.
5. **Spirit plan**: max / reserved / free, what fits next (gem Spirit costs from `poe2 kb gem`).
6. **Defences**: resists vs cap (and overcap), chaos res, armour/evasion/block, EHP and max hits; the weakest one.
7. **Tree waste**: allocated nodes that don't affect anything (test with `whatif "dealloc <node>"`), and the best
   reachable notables (`whatif "alloc <notable>"`). Respec cost is gold; say so.
8. **Gear priorities**: slot-by-slot, what stat would add the most (test with `item` in whatif where you can).
9. **Meta comparison**: how the build differs from poe.ninja's top choices (pct + date), and whether the
   difference is a choice or a gap.
10. **In-game checks**: anything not computable (aftershocks, uptime, mana sustain), with how to check it.
