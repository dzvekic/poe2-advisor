"""poe2 command line."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__, build as buildmod
from .pob import Pob, PobError

NOTICE = "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."

app = typer.Typer(no_args_is_help=True, help=f"PoE2 build advisor. {NOTICE}")


def _read_if_file(arg: str) -> str:
    """Return the file's text if arg names a file, else arg itself (a long
    PoB code is not a valid path and must not crash the check)."""
    try:
        p = Path(arg)
        if p.is_file():
            return p.read_text(encoding="utf-8")
    except OSError:
        pass
    return arg


@app.command()
def version() -> None:
    """Print version and the GGG notice."""
    typer.echo(f"poe2-advisor {__version__}\n{NOTICE}")


@app.command("import")
def import_(
    source: str = typer.Argument("-", help="PoB code, path to a file with one, path to character JSON, or - for stdin"),
    name: Optional[str] = typer.Option(None, help="Build name (defaults to the character name)"),
) -> None:
    """Import a build from a PoB share code or a /character/poe2 JSON file."""
    text = (sys.stdin.read() if source == "-" else _read_if_file(source)).strip()
    try:
        with Pob() as pob:
            if text.startswith("{"):
                b = buildmod.from_character_json(pob, text)
                if name:
                    b.name = name
            else:
                b = buildmod.from_pob_code(pob, text, name or "imported")
    except (PobError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    path = b.save()
    typer.echo(json.dumps({
        "saved": str(path), "name": b.name, "source": b.source,
        "class": b.class_name, "ascendancy": b.ascendancy, "level": b.level,
        "main_skill": b.main_skill, "stats": b.stats,
    }, indent=2))


if __name__ == "__main__":
    app()
