---
description: Brainstorm build directions or skill swaps, then test them in PoB
argument-hint: "<idea or question>"
---
Brainstorm with Jack. Prompt: $ARGUMENTS

1. Ground it: `poe2 calc <POE2_CHARACTER> --brief` for where the build is now, `poe2 meta` for what others run
   (refresh via the browser if stale), `poe2 guides` for current-patch guide setups.
2. Generate 3-5 concrete options (skill swap, ascendancy path, support package, damage type pivot). Use the KB for
   facts (`poe2 kb gem`, `poe2 kb search`), and `kb/mechanics.md` for traps; don't assume PoE1 mechanics.
3. Test each option you can in PoB with `poe2 whatif` (add the skill as a new group isn't supported yet: compare
   through existing groups, supports, tree and config). Label anything untested as **estimate** with its basis.
4. Report: a short table (option, what changes, computed delta or estimate, cost to switch, risk),
   then a recommendation and the first step.
