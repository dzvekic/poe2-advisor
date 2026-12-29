#!/usr/bin/env bash
# Sets up everything in docs/SETUP.md on Debian/Ubuntu (needs git, gcc, make, python3; run as root or with sudo).
set -euo pipefail
cd "$(dirname "$0")/.."
SUDO=$([ "$(id -u)" = 0 ] || echo sudo)

[ -f vendor/pob2/src/HeadlessWrapper.lua ] || git submodule update --init  # keeps a newer PoB from update-data

if ! echo 'local a = 1; a += 1' | luajit - 2>/dev/null; then
	tmp=$(mktemp -d)
	git clone -q https://github.com/LuaJIT/LuaJIT "$tmp/LuaJIT"
	git -C "$tmp/LuaJIT" checkout -q 2460b3ff93a1c955de3d62cfc825de7d68dc272e
	make -s -C "$tmp/LuaJIT" -j"$(nproc)"
	$SUDO make -s -C "$tmp/LuaJIT" install PREFIX=/usr/local
fi

if [ ! -f /usr/local/lib/lua/5.1/lua-utf8.so ]; then
	tmp=$(mktemp -d)
	git clone -q --depth 1 --branch 0.1.6 https://github.com/starwing/luautf8 "$tmp/luautf8"
	gcc -O2 -shared -fPIC -I/usr/local/include/luajit-2.1 "$tmp/luautf8/lutf8lib.c" -o "$tmp/lua-utf8.so"
	$SUDO install -D "$tmp/lua-utf8.so" /usr/local/lib/lua/5.1/lua-utf8.so
fi

[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -e '.[dev]'
echo "Ready: .venv/bin/poe2 --help"
