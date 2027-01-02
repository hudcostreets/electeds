import pytest

from electeds.seeds import SeedError, load
from electeds.socials import from_congress, from_wikidata, merge
from fixtures import COUNTY, STATE, write


def claim(value: str, rank: str = "normal", ended: bool = False) -> dict:
    return {
        "rank": rank,
        "mainsnak": {"datavalue": {"value": value}},
        **({"qualifiers": {"P582": [{}]}} if ended else {}),
    }


def test_from_wikidata():
    item = {"claims": {
        "P2002": [claim("OldHandle", ended=True), claim("CoryBooker"), claim("SenBooker")],  # X: both current ones
        "P2003": [claim("corybooker", rank="deprecated"), claim("senbooker")],  # Instagram: not the deprecated one
        "P2013": [claim("corybooker"), claim("senatorcorybooker", rank="preferred")],  # Facebook: the preferred one
        "P11245": [claim("SenatorBooker")],  # YouTube: its @handle, with no channel id
    }}
    assert from_wikidata(item) == {
        "x": ["CoryBooker", "SenBooker"],
        "instagram": ["senbooker"],
        "facebook": ["senatorcorybooker"],
        "youtube": ["@SenatorBooker"],
    }


def test_from_congress_and_merge():
    congress = from_congress({"twitter": "SenBooker", "facebook": "SenatorCoryBooker", "youtube": "SenCoryBooker", "youtube_id": "UC" + "a" * 22})
    assert congress == {"x": ["SenBooker"], "facebook": ["SenatorCoryBooker"], "youtube": ["UC" + "a" * 22]}
    # What's there stays first; a handle differing only in case isn't added again.
    assert merge({"facebook": ["senatorcorybooker"], "x": ["CoryBooker"]}, congress) == {
        "x": ["CoryBooker", "SenBooker"],
        "facebook": ["senatorcorybooker"],
        "youtube": ["UC" + "a" * 22],
    }


def test_bad_handle(tmp_path):
    people = "anthony-l-romano:\n  x: https://x.com/romano\n  bluesky: romano.bsky.social\n"
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY, "people.yml": people}))
    assert str(e.value).replace(f"{tmp_path}/", "").split("\n") == ["people.yml: anthony-l-romano: not x handles: ['https://x.com/romano']"]
