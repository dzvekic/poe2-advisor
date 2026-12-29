# poe2-advisor: rules for Claude

## Analysis
- Lead with a verdict, then the numbers. Direct, numbers-first.
- Every number comes from `poe2` calc output or the KB (vendor/pob2 data). Cite which.
- Anything not computed is labeled **estimate** with its basis. Say plainly what can't be confirmed and give an in-game check that would confirm it.
- Don't assume a PoE1 mechanic works the same in PoE2.

## Data and access
- Never use PoB's client_id ("pob") or any other app's credentials. Never POESESSID or undocumented GGG endpoints.
- poe.ninja: economy endpoints only via code. Builds meta only by reading the public page in a browser when Jack asks, human pace, cached 24h.
- Never commit tokens, `.env`, or anything under `data/`.
- vendor/pob2 is read-only: never edit it, never open PRs to PathOfBuilding-PoE2 (their AGENTS.md forbids AI-written PRs).

## Knowledge base
- Gem/notable/unique facts come from `poe2 kb gem`, `poe2 kb search` or `kb/cards/` (grep them). If `kb/data` is missing, run `poe2 update-data --no-pull`.
- Check `kb/mechanics.md` before explaining a mechanic; it says whether each note is PoB-verified, external or unverified.

## Running
- Passive tree questions: run `poe2 tree <build>` on the newest build. Don't write a new scan script.
- Fresh Linux machine: `tools/setup-linux.sh` does everything in docs/SETUP.md.
- `.venv/bin/pytest` (PoB tests need LuaJIT, see docs/SETUP.md).
- `poe2 import <PoB code | character.json>`, `poe2 calc <build> --brief`, `poe2 whatif <build> "<changes>"`,
  `poe2 best-support <build> <skill>`, `poe2 tree <build>`, `poe2 meta`, `poe2 guides`. Workflows live in `.claude/commands/`.
- Default build: `POE2_CHARACTER` in `.env`; league: `POE2_LEAGUE`.
- Before quoting calc numbers, check `config` in the report: PoB defaults to the endgame -60% resist penalty and no quest rewards; say which config the numbers assume.
- Momentum-style conditional supports show 0 gain unless their PoB condition is enabled; say so rather than calling them useless.
- Aftershocks are in PoB's `TotalDPS` (hit_dps) but not in average hit. The extra area they cover isn't in either.
- Meta numbers: always give poe.ninja sample size and date; they show popularity, not strength.
