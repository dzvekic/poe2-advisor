---
description: Pull the character (API or PoB code), snapshot it, and show what changed
argument-hint: "[character name | PoB code]"
---
Get the latest state of the character and show what changed. Arguments: $ARGUMENTS

1. Character: the argument if it's a name, else `POE2_CHARACTER` from `.env`.
2. If `poe2 characters` works (OAuth set up): run `poe2 sync <name>`.
   If it fails with no client_id / not signed in: ask Jack for a fresh PoB code
   (PoB2 > Import/Export Build > import character > Generate) and run `poe2 import <code>`.
   If the argument is already a PoB code, just `poe2 import` it. Never use POESESSID or PoB's client_id.
3. The command prints a diff against the previous snapshot. Summarise it in a few lines:
   level, gear swaps by slot, supports added/removed per skill, passives gained/lost.
4. Run `poe2 calc <name> --brief` and report the headline changes (main DPS, Life, EHP, resists, Spirit free).
   Check the `config` line first: if it shows resistance penalty -60 or no quest rewards on a campaign character,
   fix it with `poe2 apply <name> "config resistancePenalty = ...; config questAct ... = true"` and say so.
5. Never print or commit the PoB code; snapshots live in `data/` (gitignored).
