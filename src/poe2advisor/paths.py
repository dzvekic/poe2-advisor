"""Repository-relative locations."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POB_DIR = ROOT / "vendor" / "pob2"
POB_SRC = POB_DIR / "src"
DRIVER = ROOT / "lua" / "driver.lua"
DATA = ROOT / "data"
CHARACTERS = DATA / "characters"
BUILDS = DATA / "builds"
