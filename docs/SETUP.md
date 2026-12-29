# Setup

On Debian/Ubuntu, `tools/setup-linux.sh` does all of this.

## 1. Clone with the PoB2 submodule
    git clone --recurse-submodules <repo-url>
    # or, in an existing clone:
    git submodule update --init

## 2. LuaJIT (needs '+=' support)
PoB2 uses compound assignment (`count += 1`), which only recent upstream LuaJIT
supports. Distro packages (e.g. Ubuntu's 2.1.1703358377) fail with
`'=' expected near '+'`. Build the commit PoB2's own Dockerfile pins:

    git clone https://github.com/LuaJIT/LuaJIT && cd LuaJIT
    git checkout 2460b3ff93a1c955de3d62cfc825de7d68dc272e
    make && sudo make install PREFIX=/usr/local

macOS: same steps (Xcode command line tools). Windows: use WSL, or point
`POE2_LUAJIT` at a LuaJIT built from that commit.

## 3. lua-utf8 native module
    git clone --depth 1 --branch 0.1.6 https://github.com/starwing/luautf8 && cd luautf8
    gcc -O2 -shared -fPIC -I/usr/local/include/luajit-2.1 lutf8lib.c -o lua-utf8.so
    sudo mkdir -p /usr/local/lib/lua/5.1 && sudo cp lua-utf8.so /usr/local/lib/lua/5.1/
(macOS: `-bundle -undefined dynamic_lookup` instead of `-shared`.)

Check: `cd vendor/pob2/src && LUA_PATH="../runtime/lua/?.lua;../runtime/lua/?/init.lua;./?.lua;;" luajit HeadlessWrapper.lua </dev/null` prints "Rares loaded".

## 4. Python
    python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
    cp .env.example .env   # fill in once GGG issues a client_id
    .venv/bin/pytest
