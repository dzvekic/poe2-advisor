---
description: Current-league build meta from poe.ninja (browser read, cached 24h)
argument-hint: "[ascendancy] [skill]"
---
Show the build meta. Arguments: $ARGUMENTS (ascendancy then skill; league from `POE2_LEAGUE`).

1. `poe2 meta --ascendancy <asc> [--skill "<skill>"]`. Exit 0: show it.
2. Exit 2 (missing or older than 24 h): open the printed poe.ninja URL in the browser - one page, like a person
   would; no API calls, no crawling. Run `tools/poe_ninja_extract.js` in the page with the javascript tool,
   pipe the returned JSON to `poe2 meta save --ascendancy <asc> [--skill "<skill>"]`, close the tab, then show it.
3. Always say the sample size and date, and that it's poe.ninja ladder data (what players run, not what's best).
