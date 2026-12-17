# poe2-advisor

Personal Path of Exile 2 build analyst: imports a character, computes real numbers
with Path of Building's own engine (run headless), and answers build questions from an
offline knowledge base built from PoB's game data.

> This product isn't affiliated with or endorsed by Grinding Gear Games in any way.

Status: Phase 1 in progress. See [docs/DESIGN.md](docs/DESIGN.md) and [docs/SETUP.md](docs/SETUP.md).

## Getting a build in
GGG is not accepting new OAuth applications right now, so until a client_id exists:

1. In PoB2 desktop, import your character (Import/Export Build > character import), then **Generate** a code.
2. `poe2 import <code>` (or `poe2 import -` and paste).

`poe2 import character.json` also accepts a `/character/poe2/<name>` API response.
Snapshots go to `data/builds/<name>/` (gitignored): PoB XML + a JSON summary with the share code.
