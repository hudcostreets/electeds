"""Headshots: their licenses, and the cropped copies the site serves (`www/public/photos/<person id>.jpg`)."""

from __future__ import annotations

import time
from hashlib import sha1
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Callable
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

if TYPE_CHECKING:
    from electeds.seeds import Person

# What a `photo_license` may be, and the page that says what it allows.
LICENSES = {
    "public domain": None,
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC BY 2.0": "https://creativecommons.org/licenses/by/2.0/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 2.0": "https://creativecommons.org/licenses/by-sa/2.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "NJ.gov": "https://www.nj.gov/nj/legal.shtml",  # "anyone may view, copy or distribute State information found here"
}
REQUIRED = ("photo_url", "photo_source", "photo_credit", "photo_license")
SIZE = (320, 400)  # at most: a smaller original isn't enlarged
QUALITY = 85
USER_AGENT = "officials-headshots/1.0 (one request at a time)"
MAX_WAIT = 900  # seconds


def problems(people: dict[str, Person]) -> list[str]:
    """Photos that can't be used as the seeds have them."""
    out = []
    for p in people.values():
        have = [k for k in REQUIRED if getattr(p, k)]
        if not have and p.photo_crop is None:
            continue
        missing = [k for k in REQUIRED if k not in have]
        if missing:
            out.append(f"{p.id}: photo is missing {', '.join(missing)}")
            continue
        if p.photo_license not in LICENSES:
            out.append(f"{p.id}: photo_license {p.photo_license!r} not in {list(LICENSES)}")
        for k in ("photo_url", "photo_source"):
            if urlparse(getattr(p, k)).scheme != "https":
                out.append(f"{p.id}: {k} isn't https")
        crop = p.photo_crop
        if crop is not None and not (
            isinstance(crop, list) and len(crop) == 4 and all(type(n) is int for n in crop)
            and min(crop[:2]) >= 0 and crop[2] * SIZE[1] == crop[3] * SIZE[0] > 0
        ):
            out.append(f"{p.id}: photo_crop {crop!r} isn't [left, top, width, height] in pixels, {SIZE[0]}:{SIZE[1]}")
    return out


def out_of_date(people: dict[str, Person], out: Path) -> tuple[list[str], list[str]]:
    """Ids whose copy is missing, and of copies nobody in the seeds has a photo for."""
    want = {p.id for p in people.values() if p.photo_url}
    have = {f.stem for f in out.glob("*.jpg")}
    return sorted(want - have), sorted(have - want)


def default_crop(width: int, height: int) -> tuple[int, int, int, int]:
    """The largest box of `SIZE`'s shape, centered across and at the top, where a portrait's face is."""
    unit = min(width // 4, height // 5)
    return (width - 4 * unit) // 2, 0, 4 * unit, 5 * unit


def headshot(original: bytes, crop: list[int] | None) -> bytes:
    """The copy to serve: cropped, scaled down to fit `SIZE`, as a JPEG with no metadata."""
    from PIL import Image, ImageOps

    with Image.open(BytesIO(original)) as im:
        im = ImageOps.exif_transpose(im)
        left, top, width, height = crop or default_crop(*im.size)
        if left + width > im.width or top + height > im.height:
            raise ValueError(f"crop {crop} is outside the {im.width}×{im.height} photo")
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
        im = im.convert("RGB").crop((left, top, left + width, top + height))
        if width > SIZE[0]:
            im = im.resize(SIZE, Image.Resampling.LANCZOS)
        buf = BytesIO()
        im.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=True)
        return buf.getvalue()


def _download(url: str, say: Callable[[str], None]) -> bytes:
    while True:
        try:
            with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as r:
                return r.read()
        except HTTPError as e:
            wait = e.headers.get("Retry-After", "60")
            if e.code != 429 or not wait.isdigit() or int(wait) > MAX_WAIT:
                raise
            say(f"asked to wait {wait} s")
            time.sleep(int(wait) + 1)


def original(url: str, cache: Path, say: Callable[[str], None]) -> bytes:
    """The photo at `url`, downloaded once."""
    path = cache / (sha1(url.encode()).hexdigest()[:16] + Path(urlparse(url).path).suffix.lower())
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_download(url, say))
        time.sleep(1.5)
    return path.read_bytes()


def build(people: dict[str, Person], cache: Path, out: Path, say: Callable[[str], None]) -> tuple[int, list[str]]:
    """Write everyone's copy to `out`, and remove ones that are no longer wanted: how many were written, and the ids removed."""
    out.mkdir(parents=True, exist_ok=True)
    shown = [p for p in people.values() if p.photo_url]
    for p in shown:
        try:
            (out / f"{p.id}.jpg").write_bytes(headshot(original(p.photo_url, cache, say), p.photo_crop))
        except (HTTPError, ValueError) as e:
            raise ValueError(f"{p.id}: {p.photo_url}: {e}") from e
    _, stale = out_of_date(people, out)
    for id in stale:
        (out / f"{id}.jpg").unlink()
    return len(shown), stale
