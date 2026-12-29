# poe2-advisor

Personal Path of Exile 2 build analyst: imports a character, computes real numbers
with Path of Building's own engine (run headless), and answers build questions from an
offline knowledge base built from PoB's game data.

> This product isn't affiliated with or endorsed by Grinding Gear Games in any way.

Status: Phases 1-5 built (sync, calc/whatif, KB, meta + guides, best-support, Claude Code workflows); OAuth waits on a GGG client_id. See [docs/DESIGN.md](docs/DESIGN.md) and [docs/SETUP.md](docs/SETUP.md).

## Getting a build in
GGG is not accepting new OAuth applications right now, so until a client_id exists:

1. In PoB2 desktop, import your character (Import/Export Build > character import), then **Generate** a code.
2. `poe2 import <code>` (or `poe2 import -` and paste).

`poe2 import character.json` also accepts a `/character/poe2/<name>` API response.
Snapshots go to `data/builds/<name>/` (gitignored): PoB XML + a JSON summary with the share code.

## Commands
| Command | What it does |
|---|---|
| `poe2 import <code\|file\|->` | PoB code or character JSON -> snapshot; shows changes since the last one |
| `poe2 auth` | GGG sign-in (needs `POE2_CLIENT_ID`, `POE2_CONTACT` in `.env`) |
| `poe2 characters` | List your PoE2 characters |
| `poe2 sync [name]` | Fetch from the API, save raw JSON, snapshot, diff |
| `poe2 diff <name>` | Compare the last two snapshots (or `--old/--new` indexes) |
| `poe2 calc <build> [--brief]` | PoB-computed DPS per skill (hit + ailment), pools incl. Spirit reserved/free, resists + overcap, armour/evasion/block, EHP and max hits, recovery, support capacity |
| `poe2 whatif <build> "<changes>"` | Before/after deltas for hypothetical changes |
| `poe2 update-data` | Pull vendor/pob2, rebuild the KB, print changed gems/notables/uniques |
| `poe2 kb search <query> [--kind gem\|passive\|unique\|base]` | Search the offline KB |
| `poe2 kb gem <name> [--json]` | Full gem card: tags, family, what it supports, per-level costs/Spirit and stat text |
| `poe2 apply <build> "<changes>"` | Apply changes for real (e.g. fix PoB config) and save a new snapshot |
| `poe2 best-support <build> <skill> [--goal dps\|clear\|aoe] [--max-tier N]` | Rank every support PoB allows on the skill by PoB delta; values current supports; checks attribute capacity |
| `poe2 meta [--ascendancy X] [--skill Y]` | Cached poe.ninja meta (24 h); exit 2 + URL to read when missing/stale |
| `poe2 meta save ...` | Store a page read with `tools/poe_ninja_extract.js` (JSON on stdin) |
| `poe2 guides "<archetype>" [--save --patch P]` | Current-patch guide summaries; other-patch entries are discarded |

`<build>` is a snapshot name (latest), a snapshot `.xml`/`.json`, a file holding a PoB code, or a code.

### whatif change spec
Separate several changes with `;`:

    swap Stampede: Momentum -> Magnified Area I
    add Stampede: Brutality [level]      remove Stampede: Momentum
    off Stampede: Momentum               level Stampede: Stampede 13
    alloc Heavy Buffer                   dealloc 12345   (node name or id)
    item Weapon 1 = @mace.txt            (PoB item text in a file)
    main Boneshatter
    config resistancePenalty = -20       alloc Gemrot Skull   (quest reward, +30 Spirit)

Or pass a JSON list of ops (`[{"op": "alloc_node", "node": 12345}]`).

### What the numbers do and don't include
- All numbers are PoB's, except **support capacity** (1 support per 5 of its attribute), which PoB doesn't model; `calc` applies it and labels the source.
- For skills PoB shows as "average per use" (slams, Perfect Strike, Raise Shield...), `combined_dps` is converted to per second and `damage_per_use` holds PoB's per-use figure.
- PoB config defaults matter: endgame resistance penalty (-60%) and no quest rewards (e.g. +30 Spirit). `calc` warns when these look wrong for your level.

## Passive tree
    poe2 tree <build> --points 24

Ranks every reachable node, small ones included and with no distance limit, and plans the next points. The build is
the only input that changes: node stats and connections are saved per patch in `kb/data/tree_index-*.json` and reused
until PoB's data changes; what each node is worth is recalculated for the build you pass, once per distinct effect.
The same build again returns the saved result (`--fresh` recalculates).

Copy `docs/tree-profile.example.json` to `data/profiles/<character>.json` first. It holds what a PoB export doesn't
carry: quest rewards, enemy level, which skills count and how much, and nodes you refuse. Limits: routes are picked
greedily (with far routes also tried as the start), travel nodes all use one attribute, weapon-set passives and
ascendancy nodes are left out, and jewel sockets count as empty.

## Knowledge base
`poe2 update-data` exports PoB's loaded game data to `kb/data/*.json` (gems with per-level numbers, uniques, bases, mods, passive tree) and renders greppable cards to `kb/cards/{gems,passives,uniques}/`. These are generated and gitignored; run it after cloning and after each patch. `kb/mechanics.md` (committed) holds verified, cited notes on mechanics that trip builds up.

## Meta and guides
poe.ninja forbids third-party use of its builds API, so nothing here calls it. When asked, Claude opens the public
builds page in a browser, runs `tools/poe_ninja_extract.js` and stores the result with `poe2 meta save`; it's reused
for 24 hours. Guides are web-searched (mobalytics, maxroll, poe-vault, conquestcapped), summarised and saved with the
patch they state; guides for older patches are dropped.

## Claude Code workflows
Open the repo in Claude Code and use: `/sync`, `/audit`, `/best-support <skill> [goal]`, `/tree`, `/gear`,
`/brainstorm <idea>`, `/meta [asc] [skill]`, `/guides <archetype>` (see `.claude/commands/`).
