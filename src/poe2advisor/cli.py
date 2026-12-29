"""poe2 command line."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__, auth, build as buildmod, pobcode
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
    if os.environ.get("POE2_NO_DOTENV"):
        return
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


def _brief(report: dict) -> str:
    from .calc import _flat  # noqa: F401
    lines = []
    c = report["character"]
    lines.append(f"{c['ascendancy'] or c['class']} lvl {c['level']}")
    m = report["main_skill"]
    if m:
        lines.append(f"Main: {m['skill']}  {m['combined_dps']:,.0f} DPS (hit {m['hit_dps']:,.0f}, ailment {m['ailment_dps']:,.0f})")
    lines.append("Skills by DPS:")
    for s in report["skills"][:8]:
        lines.append(f"  {s['skill']:<32} {s['combined_dps']:>10,.0f}  ({s['uses_per_sec']:.2f}/s)")
    p = report["pools"]
    lines.append(f"Life {p['life']['max']:.0f}  ES {p['energy_shield']:.0f}  Mana {p['mana']['free']:.0f}/{p['mana']['max']:.0f}  "
                 f"Spirit {p['spirit']['free']:.0f}/{p['spirit']['max']:.0f} free")
    r = report["resistances"]
    lines.append("Res " + "  ".join(f"{el[:4]} {v['value']:.0f}%" + (f" (+{v['overcap']:.0f})" if v['overcap'] else "")
                                    for el, v in r.items()))
    d = report["defences"]
    lines.append(f"Armour {d['Armour'] or 0:.0f}  Evasion {d['Evasion'] or 0:.0f}  Block {d['BlockChance'] or 0:.0f}%  "
                 f"EHP {report['ehp']['total']:.0f}")
    sc = report["support_capacity"]
    lines.append("Support capacity (used/max): " + "  ".join(f"{a} {sc[a]['used']}/{sc[a]['max']}" for a in ("Str", "Dex", "Int")))
    for w in report["warnings"]:
        lines.append(f"! {w}")
    return "\n".join(lines)


@app.command("calc")
def calc_cmd(
    build: str = typer.Argument(..., help="Snapshot name, .xml/.json snapshot, code file, or PoB code"),
    brief: bool = typer.Option(False, "--brief", help="Human summary instead of JSON"),
) -> None:
    """Compute DPS, pools, resists, defences, EHP and support capacity with PoB's engine."""
    from . import calc as calcmod
    try:
        xml, name = calcmod.resolve_build_xml(build)
        with Pob() as pob:
            report = calcmod.calc(pob, xml, name)
    except (PobError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(_brief(report) if brief else json.dumps(report, indent=2, default=str))


@app.command("apply")
def apply_cmd(
    build: str = typer.Argument(..., help="Snapshot name, .xml/.json snapshot, code file, or PoB code"),
    changes: str = typer.Argument(..., help="Same change spec as whatif"),
    name: Optional[str] = typer.Option(None, help="Snapshot name to save under (default: the build's name)"),
) -> None:
    """Apply changes for real and save the result as a new snapshot (e.g. fix PoB config)."""
    from . import calc as calcmod
    try:
        xml, ref_name = calcmod.resolve_build_xml(build)
        spec = calcmod.parse_changes(changes)
        with Pob() as pob:
            pob.load_xml(xml, ref_name)
            applied = pob.request("apply", changes=spec)["applied"]
            new_xml = pob.save_xml()
            b = buildmod.from_pob_code(pob, pobcode.encode(new_xml), name or ref_name)
            b.source = "edited"
    except (PobError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    prev = buildmod.snapshots(b.name)
    path = b.save()
    typer.echo("\n".join(applied))
    _print_build(b, path)
    if prev:
        typer.echo(diffmod.diff(buildmod.load(prev[-1]), b).render())


@app.command("whatif")
def whatif_cmd(
    build: str = typer.Argument(..., help="Snapshot name, .xml/.json snapshot, code file, or PoB code"),
    changes: str = typer.Argument(..., help="e.g. 'swap Stampede: Momentum -> Magnified Area I; alloc Heavy Buffer'"),
    all_: bool = typer.Option(False, "--all", help="Include unchanged-skill noise and the full after report"),
) -> None:
    """Apply hypothetical changes and show before/after deltas (PoB-computed)."""
    from . import calc as calcmod
    try:
        xml, name = calcmod.resolve_build_xml(build)
        spec = calcmod.parse_changes(changes)
        with Pob() as pob:
            res = calcmod.whatif(pob, xml, spec, name)
    except (PobError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    if not all_:
        res.pop("after")
    typer.echo(json.dumps(res, indent=2, default=str))


@app.command("best-support")
def best_support_cmd(
    build: str = typer.Argument(..., help="Snapshot name, .xml/.json snapshot, code file, or PoB code"),
    skill: str = typer.Argument(..., help="Skill to support, e.g. Stampede"),
    goal: str = typer.Option("dps", help="dps | boss | clear | aoe"),
    max_tier: int = typer.Option(5, help="Highest uncut support tier you can use"),
    lineage: bool = typer.Option(False, help="Include lineage (unique) supports"),
    top: int = typer.Option(10),
    all_: bool = typer.Option(False, "--all", help="Also list no-gain and over-capacity candidates"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Rank every support PoB allows on a skill (PoB-computed deltas, attribute capacity checked)."""
    from . import calc as calcmod
    from . import supports
    try:
        xml, name = calcmod.resolve_build_xml(build)
        with Pob() as pob:
            res = supports.best_support(pob, xml, name, skill, goal, max_tier, lineage)
    except (PobError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(json.dumps(res, indent=2, default=str) if json_out else supports.render(res, top, all_))


@app.command("tree")
def tree_cmd(
    build: str = typer.Argument(..., help="Snapshot name, .xml/.json snapshot, code file, or PoB code"),
    profile: Optional[Path] = typer.Option(None, help="Scoring profile (default: data/profiles/<POE2_CHARACTER>.json)"),
    points: int = typer.Option(24, min=1, help="Passive points to plan"),
    compare: int = typer.Option(6, min=0, help="Far routes to try as a different start"),
    workers: int = typer.Option(4, min=1, help="PoB processes to run at once"),
    fresh: bool = typer.Option(False, "--fresh", help="Ignore a saved result for this exact build"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Rank the whole passive tree for a build and plan the next points (PoB-computed)."""
    import os
    from . import calc as calcmod, tree
    path = profile or tree.PROFILES / f"{os.environ.get('POE2_CHARACTER', 'default')}.json"
    try:
        if not path.exists():
            raise ValueError(f"no profile at {path}: copy docs/tree-profile.example.json there and edit it")
        xml, _ = calcmod.resolve_build_xml(build)
        res = tree.rank(xml, tree.Profile.load(path), points, compare, workers, use_cache=not fresh)
    except (PobError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(json.dumps(res, indent=2) if json_out else tree.render(res))


kb_app = typer.Typer(no_args_is_help=True, help="Offline PoE2 knowledge base (from PoB data).")
app.add_typer(kb_app, name="kb")


@kb_app.command("search")
def kb_search(
    query: str = typer.Argument(...),
    kind: Optional[str] = typer.Option(None, help="gem, passive, unique or base"),
    limit: int = typer.Option(20),
) -> None:
    """Search gems, notables/keystones, uniques and bases by name and text."""
    from . import kb
    kinds = (kind,) if kind else ("gem", "passive", "unique", "base")
    try:
        hits = kb.search(query, kinds, limit)
    except FileNotFoundError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    if not hits:
        typer.echo("No matches.")
    for h in hits:
        typer.echo(f"{h.kind:<8} {h.name:<36} {h.snippet[:90]}" + (f"  ({h.card})" if h.card else ""))


@kb_app.command("gem")
def kb_gem(name: str = typer.Argument(...), json_out: bool = typer.Option(False, "--json")) -> None:
    """Show everything about one gem (card, or raw JSON with --json)."""
    from . import kb
    try:
        g = kb.find_gem(name)
    except (KeyError, FileNotFoundError) as e:
        typer.echo(f"error: {e.args[0] if e.args else e}", err=True)
        raise typer.Exit(1)
    typer.echo(json.dumps(g, indent=2) if json_out else kb.gem_card(g))


@app.command("update-data")
def update_data(
    pull: bool = typer.Option(True, help="git pull the PoB submodule first"),
) -> None:
    """Update vendor/pob2, rebuild the KB and print what changed."""
    import subprocess
    from . import kb
    from .paths import POB_DIR
    if pull:
        r = subprocess.run(["git", "-C", str(POB_DIR), "pull", "--ff-only", "origin", "dev"],
                           capture_output=True, text=True)
        typer.echo((r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr) else "pulled")
        if r.returncode:
            typer.echo("warning: submodule pull failed; rebuilding from the current checkout", err=True)
    try:
        cl, counts = kb.build()
    except Exception as e:  # noqa: BLE001
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(f"KB rebuilt: {counts}")
    typer.echo(cl.render())


def _league(league: Optional[str]) -> str:
    import os
    lg = league or os.environ.get("POE2_LEAGUE")
    if not lg:
        typer.echo("error: pass --league or set POE2_LEAGUE in .env", err=True)
        raise typer.Exit(1)
    return lg


meta_app = typer.Typer(help="Current-league build meta from poe.ninja (browser-read, cached 24 h).",
                       invoke_without_command=True)
app.add_typer(meta_app, name="meta")


@meta_app.callback()
def meta_show(
    ctx: typer.Context,
    cls: Optional[str] = typer.Option(None, "--class", help="Class (e.g. Warrior)"),
    ascendancy: Optional[str] = typer.Option(None, help="Ascendancy (e.g. Titan); poe.ninja filters by it as 'class'"),
    skill: Optional[str] = typer.Option(None, help="Main skill, e.g. Stampede"),
    league: Optional[str] = typer.Option(None),
    top: int = typer.Option(10),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Show cached meta; if missing or older than 24 h, print the page to read (exit code 2)."""
    if ctx.invoked_subcommand:
        return
    from . import meta
    lg, c = _league(league), ascendancy or cls
    data = meta.load(lg, c, skill)
    if not data or not data["fresh"]:
        state = "stale" if data else "missing"
        typer.echo(f"{state}: read {meta.url_for(lg, c, skill)} in a browser, run tools/poe_ninja_extract.js, "
                   f"then pipe the JSON to `poe2 meta save{' --ascendancy ' + c if c else ''}"
                   f"{' --skill ' + skill if skill else ''}`", err=True)
        if data:
            typer.echo(meta.render(data, top))
        raise typer.Exit(2)
    typer.echo(json.dumps(data, indent=2) if json_out else meta.render(data, top))


@meta_app.command("save")
def meta_save(
    cls: Optional[str] = typer.Option(None, "--class"),
    ascendancy: Optional[str] = typer.Option(None),
    skill: Optional[str] = typer.Option(None),
    league: Optional[str] = typer.Option(None),
) -> None:
    """Store extracted poe.ninja page data (JSON on stdin)."""
    from . import meta
    try:
        raw = json.loads(sys.stdin.read())
        if isinstance(raw, str):  # the extractor returns a JSON string
            raw = json.loads(raw)
        path = meta.save(_league(league), ascendancy or cls, skill, raw)
    except (ValueError, json.JSONDecodeError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(f"saved {path}")


@app.command()
def guides(
    archetype: str = typer.Argument(..., help="e.g. 'Titan Stampede'"),
    save: bool = typer.Option(False, "--save", help="Store guide summaries (JSON list on stdin)"),
    patch: Optional[str] = typer.Option(None, help="Current game patch (required with --save)"),
) -> None:
    """Current-patch guide notes (web-searched by Claude; entries for other patches are discarded)."""
    from . import meta
    if save:
        if not patch:
            typer.echo("error: --save needs --patch", err=True)
            raise typer.Exit(1)
        try:
            path = meta.save_guides(archetype, patch, json.loads(sys.stdin.read()))
        except (ValueError, json.JSONDecodeError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"saved {path}")
        return
    data = meta.load_guides(archetype)
    if not data:
        typer.echo(f"no guides saved for {archetype!r}; web-search current-patch guides, then "
                   f"`poe2 guides {archetype!r} --save --patch <patch>`", err=True)
        raise typer.Exit(2)
    typer.echo(f"{data['archetype']} (patch {data['patch']}, saved {data['age_days']:.1f} days ago)")
    for g in data["guides"]:
        typer.echo(f"- {g['title']} ({g.get('source', '')}, updated {g['updated']}) {g['url']}\n  {g['summary']}")
        if g.get("setup"):
            typer.echo(f"  setup: {g['setup']}")
    if data.get("discarded_stale"):
        typer.echo("discarded (other patch): " + ", ".join(data["discarded_stale"]))


if __name__ == "__main__":
    app()
