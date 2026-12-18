"""Bridge to a long-lived headless Path of Building process (lua/driver.lua).

The driver speaks JSON lines; responses are prefixed with SENTINEL so PoB's own
console output can be skipped.
"""
from __future__ import annotations

import itertools
import json
import os
import shutil
import subprocess
from typing import Any

from .paths import DRIVER, POB_DIR, POB_SRC

SENTINEL = "@@POE2ADV@@ "


class PobError(RuntimeError):
    pass


def find_luajit() -> str:
    exe = os.environ.get("POE2_LUAJIT") or "luajit"
    path = shutil.which(exe)
    if not path:
        raise PobError(
            f"LuaJIT not found ({exe!r}). PoB2 needs a LuaJIT recent enough for '+=' "
            "(upstream commit 2460b3ff or later); see docs/SETUP.md."
        )
    return path


class Pob:
    def __init__(self, luajit: str | None = None):
        if not (POB_SRC / "HeadlessWrapper.lua").exists():
            raise PobError(f"{POB_DIR} is empty: run `git submodule update --init`.")
        env = dict(os.environ)
        env["LUA_PATH"] = "../runtime/lua/?.lua;../runtime/lua/?/init.lua;./?.lua;;"
        env.pop("CI", None)
        self._proc = subprocess.Popen(
            [luajit or find_luajit(), str(DRIVER)],
            cwd=POB_SRC,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
        )
        self._ids = itertools.count(1)
        self.log: list[str] = []
        self.request("ping")

    def request(self, cmd: str, **kwargs: Any) -> Any:
        req_id = next(self._ids)
        assert self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(json.dumps({"cmd": cmd, "id": req_id, **kwargs}) + "\n")
        self._proc.stdin.flush()
        for line in self._proc.stdout:
            if line.startswith(SENTINEL):
                resp = json.loads(line[len(SENTINEL):])
                if resp.get("id") not in (req_id, None):
                    continue
                if not resp.get("ok"):
                    err = PobError(resp.get("error", "unknown PoB error"))
                    err.trace = resp.get("trace")
                    raise err
                return resp["result"]
            self.log.append(line.rstrip("\n"))
        raise PobError("PoB exited unexpectedly:\n" + "\n".join(self.log[-20:]))

    # convenience wrappers
    def load_xml(self, xml: str, name: str = "build") -> dict:
        return self.request("load_xml", xml=xml, name=name)

    def load_character_json(self, text: str) -> dict:
        return self.request("load_character_json", json=text)

    def save_xml(self) -> str:
        return self.request("save_xml")["xml"]

    def close(self) -> None:
        if self._proc.poll() is None:
            assert self._proc.stdin
            self._proc.stdin.close()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()

    def __enter__(self) -> "Pob":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
