"""Path of Building share codes: base64url(zlib(xml)).

Matches PoB2's ImportTab: common.base64.encode(Deflate(xml)) with + -> - and / -> _.
PoB's headless Deflate/Inflate are stubs, so this side does the compression.
"""
import base64
import re
import zlib

_URL_RE = re.compile(r"^https?://")


def decode(code: str) -> str:
    code = code.strip()
    if _URL_RE.match(code):
        raise ValueError(
            "That is a link, not a code. Open it in PoB2 and use Export > Generate, "
            "or paste the code itself."
        )
    padded = code + "=" * (-len(code) % 4)
    raw = base64.urlsafe_b64decode(padded)
    return zlib.decompress(raw).decode("utf-8")


def encode(xml: str) -> str:
    raw = zlib.compress(xml.encode("utf-8"), 9)
    return base64.urlsafe_b64encode(raw).decode("ascii")
