---
description: Passive tree review - best next points over the whole tree, wasted points
argument-hint: "[build] [points]"
---
Review the passive tree. Arguments: $ARGUMENTS (default build `POE2_CHARACTER`).

1. Run `poe2 tree <build> --points <n>` on the newest build. It covers every reachable node with no distance
   limit, small nodes included, and reuses the saved tree data. Never write a new scan script.
   It needs `data/profiles/<character>.json`; if that's missing, copy `docs/tree-profile.example.json` and check
   quest rewards, enemy level and refused nodes against what the player has said.
2. The output's `Check:` line must show the same number twice. If it doesn't, say so and don't trust the plan.
3. For nodes marked "PoB can't read all of this", look the node up with `poe2 kb search` and say what's missing.
4. Wasted points: for allocated notables (`nodes` in the snapshot JSON), `poe2 whatif <build> "dealloc <node>"`.
   ~0 loss means a respec candidate; say why.
5. Report: verdict, the picks in order with points and gains, what each path gives apart from its notable, the
   config used, and what to check in-game. Don't recommend churn under ~3% gain unless it fixes a defence hole.
