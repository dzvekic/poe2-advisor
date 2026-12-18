---
description: Gear priorities and upgrade checks, slot by slot, with PoB deltas
argument-hint: "[build] [slot | item text file]"
---
Gear review. Arguments: $ARGUMENTS (default build `POE2_CHARACTER`).

1. `poe2 calc <build>`: resists (and overcap), attributes vs requirements, Spirit, EHP, main DPS.
2. For a specific item (Jack pastes the item text): save it to a file in `data/tmp/` and run
   `poe2 whatif <build> "item <Slot> = @data/tmp/<file>.txt"`; report the full delta, including resists that drop
   below cap and attribute requirements that break (supports over capacity).
3. For general priorities, per slot: what the current item gives, what stat would add most. Test stat value by
   writing a rare with that one mod and applying it with `item` (label these as test items).
   Weapon: compare physical DPS / skill levels. Uniques: `poe2 kb search --kind unique` and cards in `kb/cards/uniques/`.
4. Prices: poe.ninja economy endpoints are allowed in code; builds pages only via the browser on request.
5. Report: verdict, then a ranked slot list (gain per expected cost), then must-keep stats (resists, attributes).
