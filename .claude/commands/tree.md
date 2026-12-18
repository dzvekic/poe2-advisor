---
description: Passive tree review - wasted points, best next notables, respec options
argument-hint: "[build] [goal: dps|defence|both]"
---
Review the passive tree. Arguments: $ARGUMENTS (default build `POE2_CHARACTER`).

1. `poe2 calc <build>` for the baseline; note config.
2. Allocated notables/keystones: the snapshot JSON (`data/builds/<name>/*.json`, `nodes`) lists them.
   For each notable, `poe2 whatif <build> "dealloc <node>"` and record the loss (DPS %, Life, EHP, resists).
   Nodes with ~0 loss are candidates for respec; say why (e.g. weapon-set only, wrong damage type).
3. Candidates to take: search the KB (`poe2 kb search "<theme>" --kind passive`, cards in `kb/cards/passives/`)
   for notables matching the build's damage and defence. For each, `poe2 whatif "alloc <notable>"` -
   the driver paths to it, so the delta includes travel nodes; say how many points it cost.
4. Ascendancy: compare unallocated ascendancy notables the same way (whatif alloc/dealloc swaps).
5. Report: verdict, ranked list of (remove X, add Y) pairs with the net delta and point cost, and what to check
   in-game. Respec costs gold; don't recommend churn under ~3% gain unless it fixes a defence hole.
