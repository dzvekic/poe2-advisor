"""poe2 command line."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__, auth, build as buildmod
from . import diff as diffmod
from .api import ApiError, PoeApi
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
    prev = buildmod.snapshots(b.name)
    _print_build(b, b.save())
    if prev:
        typer.echo(diffmod.diff(buildmod.load(prev[-1]), b).render())


def _load_dotenv() -> None:
    """Minimal .env reader so POE2_* settings work without exporting them."""
    import os
    from .paths import ROOT
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


def _print_build(b: buildmod.Build, path: Path) -> None:
    typer.echo(json.dumps({
        "saved": str(path), "name": b.name, "source": b.source,
        "class": b.class_name, "ascendancy": b.ascendancy, "level": b.level,
        "main_skill": b.main_skill, "stats": b.stats,
    }, indent=2))


@app.command("auth")
def auth_cmd(logout: bool = typer.Option(False, help="Forget stored tokens")) -> None:
    """Sign in to GGG (OAuth + PKCE, loopback redirect) and store tokens."""
    store = auth.TokenStore()
    if logout:
        store.clear()
        typer.echo("Signed out.")
        return
    try:
        cid = auth.client_id()
        import httpx
        with httpx.Client(timeout=30, headers={"User-Agent": auth.user_agent(cid)}) as http:
            tokens = auth.login(http, cid)
    except auth.AuthError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    store.save(tokens)
    typer.echo(f"Signed in{' as ' + tokens.username if tokens.username else ''}. "
               "Refresh lasts 7 days for public clients; run `poe2 auth` again after that.")


@app.command()
def characters() -> None:
    """List your PoE2 characters."""
    try:
        chars = PoeApi().characters()
    except (auth.AuthError, ApiError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    for c in chars:
        mark = "*" if c.get("current") else " "
        typer.echo(f"{mark} {c.get('name')}  {c.get('class')} {c.get('level')}  {c.get('league')}")


@app.command("sync")
def sync_cmd(character: Optional[str] = typer.Argument(None)) -> None:
    """Fetch a character from GGG's API, snapshot it, and show changes since the last sync."""
    from . import sync as syncmod
    try:
        api = PoeApi()
        with Pob() as pob:
            b, raw_path = syncmod.sync(api, pob, character)
    except (auth.AuthError, ApiError, PobError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    prev = buildmod.snapshots(b.name)
    path = b.save()
    _print_build(b, path)
    typer.echo(f"raw JSON: {raw_path}")
    if prev:
        typer.echo(diffmod.diff(buildmod.load(prev[-1]), b).render())


@app.command("diff")
def diff_cmd(
    name: str = typer.Argument(..., help="Build/character name"),
    old: int = typer.Option(-2, help="Index of the older snapshot (default: previous)"),
    new: int = typer.Option(-1, help="Index of the newer snapshot (default: latest)"),
) -> None:
    """Show what changed between two snapshots of a build."""
    snaps = buildmod.snapshots(name)
    if len(snaps) < 2:
        typer.echo(f"need at least 2 snapshots of {name!r}, found {len(snaps)}", err=True)
        raise typer.Exit(1)
    typer.echo(diffmod.diff(buildmod.load(snaps[old]), buildmod.load(snaps[new])).render())


if __name__ == "__main__":
    app()
