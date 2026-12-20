from io import BytesIO

import pytest
from PIL import Image

from electeds.photos import build, headshot, out_of_date, problems
from electeds.seeds import Person

PHOTO = dict(
    photo_url="https://example.org/jane.png",
    photo_source="https://example.org/about-jane",
    photo_credit="Sam Roe",
    photo_license="CC BY 4.0",
)


@pytest.mark.parametrize("attrs, expected", [
    ({}, []),
    (PHOTO, []),
    ({**PHOTO, "photo_crop": [10, 0, 400, 500]}, []),
    ({"photo_url": PHOTO["photo_url"]}, ["jane-doe: photo is missing photo_source, photo_credit, photo_license"]),
    ({"photo_crop": [10, 0, 400, 500]}, ["jane-doe: photo is missing photo_url, photo_source, photo_credit, photo_license"]),
    (
        {**PHOTO, "photo_license": "CC BY-NC 4.0"},
        [
            "jane-doe: photo_license 'CC BY-NC 4.0' not in ['public domain', 'CC0', 'CC BY 2.0', 'CC BY 3.0', 'CC BY 4.0', "
            "'CC BY-SA 2.0', 'CC BY-SA 3.0', 'CC BY-SA 4.0', 'NJ.gov']",
        ],
    ),
    ({**PHOTO, "photo_source": "http://example.org"}, ["jane-doe: photo_source isn't https"]),
    (
        {**PHOTO, "photo_crop": [10, 0, 400, 400]},
        ["jane-doe: photo_crop [10, 0, 400, 400] isn't [left, top, width, height] in pixels, 320:400"],
    ),
])
def test_problems(attrs, expected):
    assert problems({"jane-doe": Person("jane-doe", "Jane Doe", **attrs)}) == expected


def png(size, box=None) -> bytes:
    """White, with `box` (left, top, right, bottom) red."""
    im = Image.new("RGB", size, "white")
    if box:
        im.paste("red", box)
    buf = BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def colors(jpeg: bytes) -> tuple[tuple[int, int], set[str]]:
    """Its size, and whether its corners and center are (about) red or white."""
    with Image.open(BytesIO(jpeg)) as im:
        w, h = im.size
        spots = [im.getpixel(p) for p in ((5, 5), (w - 6, 5), (5, h - 6), (w - 6, h - 6), (w // 2, h // 2))]
        return im.size, {"red" if g < 60 else "white" if g > 200 else "other" for _, g, _ in spots}


@pytest.mark.parametrize("size, red, crop, expected", [
    ((1000, 1000), (100, 0, 900, 1000), None, ((320, 400), {"red"})),  # uncropped: the middle, from the top
    ((1000, 1000), (200, 300, 600, 800), [200, 300, 400, 500], ((320, 400), {"red"})),
    ((100, 200), (0, 0, 100, 125), None, ((100, 125), {"red"})),  # not enlarged
])
def test_headshot(size, red, crop, expected):
    assert colors(headshot(png(size, red), crop)) == expected


def test_headshot_crop_outside():
    with pytest.raises(ValueError) as e:
        headshot(png((300, 300)), [0, 0, 400, 500])
    assert str(e.value) == "crop [0, 0, 400, 500] is outside the 300×300 photo"


def test_build(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr("electeds.photos._download", lambda url, say: fetched.append(url) or png((400, 500)))
    monkeypatch.setattr("electeds.photos.time.sleep", lambda s: None)
    people = {"jane-doe": Person("jane-doe", "Jane Doe", **PHOTO), "al-roe": Person("al-roe", "Al Roe")}
    cache, out = tmp_path / "cache", tmp_path / "out"
    out.mkdir()
    (out / "gone.jpg").write_bytes(b"")
    assert out_of_date(people, out) == (["jane-doe"], ["gone"])
    assert build(people, cache, out, print) == (1, ["gone"])
    first = (out / "jane-doe.jpg").read_bytes()
    assert build(people, cache, out, print) == (1, [])
    assert (out / "jane-doe.jpg").read_bytes() == first
    assert fetched == [PHOTO["photo_url"]]  # once: then from the cache
    assert out_of_date(people, out) == ([], [])
