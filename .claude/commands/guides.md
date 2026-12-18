---
description: Find current-patch guides for an archetype and save summaries
argument-hint: "<archetype, e.g. Titan Stampede>"
---
Guides for: $ARGUMENTS

1. `poe2 guides "<archetype>"`. If saved and under ~7 days old, show it.
2. Otherwise find the current patch (web search: "Path of Exile 2 patch notes" - GGG forum / poe2wiki Version page),
   then web-search mobalytics.gg, maxroll.gg, poe-vault.com and conquestcapped.com for the archetype.
3. Read each candidate page. Record title, url, source, patch it states, last-updated date, a 2-3 line summary of
   the setup (supports, ascendancy order, key passives, Spirit skills, gear). If a page gives no patch, use
   its league/date and say so.
4. Pipe the JSON list to `poe2 guides "<archetype>" --save --patch <current patch>`. Entries for other patches are
   discarded automatically (they're listed as discarded).
5. Summarise: where guides agree, where they differ, and what differs from Jack's build.
