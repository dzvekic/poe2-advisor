# poe2-advisor: design (Phase 0)

Status: 2026-12-18. Phases 0-5 built; GGG OAuth waits on app registration (applications closed). PoB2 reference commit: `cce19dd` (dev, 2026-12-24).

## Phase 0 findings that change the plan

1. **GGG is not accepting new OAuth apps right now.** The developer docs' "Registering your Application" section reads: *"We are currently unable to process new applications."* No address or form is given. Historically requests went to `oauth@grindinggear.com` and were "low priority" with slow or no replies. So the OAuth path (Phase 1 `poe2 auth`) is **blocked on GGG**, not on us. We build it anyway (mocked tests) so it switches on the day a client_id arrives.
2. **poe.ninja forbids third-party use of its builds/character/PoB endpoints.** Its API page says only the economy endpoints are public; builds/profiles, character, PoB and auth endpoints are "internal ... not for third-party use", and misbehaving clients get blocked. That removes fallback (a) (poe.ninja character data) and the planned `poe2 meta` scraper of the builds API.
3. **PoB already contains everything for JSON -> build.** `HeadlessWrapper.lua` ships `loadBuildFromJSON(characterJSON)`, which calls `ImportTab:ImportItemsAndSkills` and `ImportTab:ImportPassiveTreeAndJewels` on a `/character/poe2/<name>` payload. No reimplementation needed.

## Layer 1: Character sync

**Official API (target path).**
- Public client, Authorization Code + PKCE (S256), verifier with >= 32 bytes of entropy (PoB's own uses only a 32-bit `math.random` seed; we won't copy that).
- Endpoints: `https://www.pathofexile.com/oauth/authorize`, `.../oauth/token`. API base `https://api.pathofexile.com`.
- Scopes: `account:profile` (GET `/profile`) and `account:characters` (GET `/character/poe2`, `/character/poe2/<name>`). `account:leagues` optional. `service:*` scopes are not available to public clients (so no `/league` list, no ladder).
- Redirect: loopback with fixed ports registered up front, e.g. `http://127.0.0.1:49152/callback` (+49153, 49154 as fallbacks). GGG's example uses 127.0.0.1; PoB uses `http://localhost:49082-49084`.
- Token lifetimes (public): access 10 h, refresh 7 days, refresh tokens rotate and do **not** extend the 7-day window, so Jack re-consents about weekly. Auth codes expire in 30 s.
- Storage: OS keychain via `keyring`; fallback `data/.tokens.json` with 0600, gitignored.
- Rate limits: parse `X-Rate-Limit-Policy`, `X-Rate-Limit-Rules`, `X-Rate-Limit-<rule>` (`hits:period:penalty`) and `-State`; obey `Retry-After` on 429. All public clients share one pool, and repeated 4xx also earns restrictions, so: no retries on 4xx other than one refresh on 401, and a minimum gap between calls. PoB's policy names are `character-list-request-limit-poe2` / `character-request-limit-poe2`.
- Required headers: `User-Agent: OAuth <client_id>/<version> (contact: <email>)`.
- Response shape (poe2): `character.{class, level, league, equipment[], jewels[], skills[] (poe2 only), passives.{hashes[], specialisations.set1..set3 (weapon-set nodes), skill_overrides (attribute choices), jewel_data, quest_stats}}`. Ascendancy is read from `class`.
- Raw JSON saved to `data/characters/<name>/<UTC timestamp>.json`.

**Fallbacks until GGG registers us** (all produce the same normalized build object = PoB build XML + our summary JSON):
- (a) **PoB share code** (primary fallback). Jack imports in PoB2 desktop (PoB's own OAuth, Jack's own consent, legitimate) and copies the code, or uses poe.ninja's "Open in PoB" button himself. We decode (base64url + zlib -> XML). Two clicks, not zero, but exact.
- (b) **Pasted character JSON** if Jack obtains it some other sanctioned way (same path as OAuth).
- (c) **Screenshots** -> Claude reads them into a partial build, labeled "unverified, from screenshot".
- Dropped: poe.ninja character endpoints (forbidden), POESESSID / `character-window` endpoints (forbidden by GGG: no reverse-engineered endpoints), PoB's `pob` client_id.

**Conversion.** Run PoB headless (cwd `vendor/pob2/src`, LuaJIT), call `loadBuildFromJSON(json.character)`, then pick the main skill (`ImportTab:GuessMainSocketGroup`) and export `build:SaveDB("code")` -> XML; share code = base64url(Deflate(xml)), the same as `ImportTab.lua:136`. A thin Lua driver script in our repo; no patches to vendor/pob2.

**Diff.** Compare normalized snapshots: items per slot (mods), gems + supports per skill, allocated node ids (named via tree.json), and the calc summary.

## Layer 2: Calc engine

- LuaJIT native first (`luajit` + PoB's `runtime/lua` libs); PoB's `Dockerfile` (alpine, LuaJIT pinned commit) as fallback. Note it is built for the busted test suite, so we'd add our own small image.
- One long-lived Lua process speaking JSON lines over stdin/stdout (startup loads ~85 MB of data, so we don't spawn per query).
- `calc`: read `build.calcsTab.mainOutput` (and per-skill outputs by switching main socket group). `whatif`: mutate via PoB's own objects (socket group gem list, `spec:AllocNode/DeallocNode`, item slot swap), recalc, return deltas.
- Config: we use the build's own PoB config and report the parts that move numbers most (resistance penalty, quest rewards, enemy type); `whatif "config <var> = <value>"` changes them.
- Implemented (Phase 2): `lua/driver.lua` `calc_full` iterates every socket group and active skill; `apply` runs edit ops (gem swap/add/remove/level/toggle, node alloc/dealloc, item swap, main skill, config). PoB's "average per use" skills are converted to per-second DPS.
- Support capacity (1 support per 5 of its attribute) is NOT in PoB (`calcLib.getGemStatRequirement` returns 0 for supports); computed in `calc.py` from gem colour, source: mobalytics attributes guide (2026-09-22). Verify in game.

## Layer 3: Knowledge base

Source of truth: `vendor/pob2/src` (generated from GGG game files; header "Gem data (c) Grinding Gear Games").
- `Data/Gems.lua`: per gem name, tags, `gemType`, `gemFamily` (the "one support per family" key), `reqStr/reqDex/reqInt` (weighting 0-100), `Tier`, `naturalMaxLevel`, `grantedEffectId`.
- `Data/Skills/{act,sup}_{str,dex,int}.lua`, `other.lua`, `minion.lua`, `spectre.lua`: ~1,840 entries with per-level stats, `manaMultiplier` (cost), `spiritReservationFlat`, `requireSkillTypes` / `excludeSkillTypes` (what a support can / cannot support), constant stats.
- `Data/Uniques/*.lua`, `Data/Bases/*.lua`, `Data/Mod*.lua` (ModItem, ModJewel, ModRunes, ...), `Data/StatDescriptions/*` for turning stat ids into readable text.
- `TreeData/1_0/tree.lua` (latest of 0_1..1_0): nodes, notables, keystones, ascendancies, coordinates, connections.
- Parse with LuaJIT itself (dump tables to JSON) rather than `lupa`, so the KB loader runs in the same runtime that the data was written for.
- Mechanics notes (kb/mechanics.md) cite either PoB code/data paths or official patch notes. One example already checked: supports carry `gemFamily` and `excludeSkillTypes = {UsedByProxy, Triggered, Persistent}` (Momentum), which backs "triggered skills don't get 'use yourself' supports". The "support needs +5 attribute" rule is to be verified in Phase 3; PoB data stores supports' attribute as `reqDex = 100` style weightings, not a flat 5.
- `update-data`: pull vendor/pob2 (`dev`), rebuild, diff old vs new KB JSON; changelog saved to kb/changelog/.
- Implemented (Phase 3): `lua/export_kb.lua` dumps PoB's *loaded* data (so values match the calc engine), including per-level stats with PoB's own interpolation (`calcLib.buildSkillInstanceStats`) and stat text via `data.describeStats`. Generated files are gitignored (~30 MB).

## Layer 4: Meta and guides

- poe.ninja **economy** endpoints (`/poe2/api/economy/...`) are allowed: descriptive User-Agent with contact, ETag/conditional requests, cache >= 1 h (PoE2 data refreshes about hourly), no concurrency.
- poe.ninja **builds** meta (ascendancy share, top skills): not via API (forbidden). **Decided (Jack, 2026-12-17): Claude reads the public builds page in a browser only when asked, at human pace, results cached 24 h in `data/meta/`. No scripted calls to poe.ninja's builds API.**
- Guides: web search on demand; record patch and updated date, discard anything older than the current patch.

## Layer 5: Workflows

`.claude/commands/` for /sync, /audit, /best-support, /tree, /gear, /brainstorm as specified. Each command must cite KB entries or calc output for every number, and label anything else "estimate".

## Repo and safety

- Python 3.11+, typer, pytest; layout as specified (`src/poe2advisor/`, `vendor/pob2` submodule, `kb/`, `data/` gitignored, `docs/`, `.claude/commands/`).
- Never commit tokens or character data; `.env.example` only (`POE2_CLIENT_ID=`, `POE2_CONTACT=`).
- Show GGG's required notice in README and CLI `--version`: "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."
- PoB2's AGENTS.md forbids AI-written PRs to their repo; we only consume it read-only and never send it PRs.

## As built: phases 4-5 (2026-12-18)
- `poe2 meta`: cache at `data/meta/<league>/<class>-<skill>.json`, 24 h TTL; filled only by a browser read of the
  public poe.ninja builds page + `tools/poe_ninja_extract.js`. Exit 2 with the URL when missing or stale.
- `poe2 guides`: saved summaries per archetype at `data/guides/`, each with patch and updated date; entries whose patch
  differs from the current patch are discarded and listed.
- `poe2 best-support`: driver handlers `supports_for` (PoB's `calcLib.canGrantedEffectSupportActiveSkill`) and
  `rank_supports` (add/swap each candidate in place, recalc, restore). Same-family candidates become swaps. ~1 min for
  ~300 candidates. Goals: dps/boss (combined DPS), aoe (radius), clear (radius^2 x DPS, a heuristic).
- Slash commands in `.claude/commands/`: sync, audit, best-support, tree, gear, brainstorm, meta, guides.
- Known gaps: PoB counts aftershock hits but not their extra area; adding a brand-new skill group via whatif isn't supported yet.
