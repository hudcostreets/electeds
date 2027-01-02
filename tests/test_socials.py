import pytest

from electeds.seeds import Person, SeedError, load
from electeds.socials import additions, from_congress, from_wikidata, merge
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


def test_additions():
    people = {
        "jane-doe": Person("jane-doe", "Jane Doe", socials={"x": ["JaneDoe"]}, socials_sources=["https://county.gov/doe"]),
        "john-roe": Person("john-roe", "John Roe"),
        "max-poe": Person("max-poe", "Max Poe"),
    }
    updates, errors = additions(people, {
        "jane-doe": {"x": ["janedoe", "CommDoe"], "instagram": "jane.doe", "sources": ["https://janedoe.com", "https://county.gov/doe"]},
        "john-roe": {"facebook": "https://facebook.com/roe", "sources": ["https://roe.com"]},
        "ann-lee": {"x": "AnnLee", "sources": ["https://lee.com"]},
        "max-poe": {"x": "MaxPoe"},
    })
    # "janedoe" is "JaneDoe" already; the sources they had stay first.
    assert updates == {"jane-doe": {
        "x": ["JaneDoe", "CommDoe"],
        "instagram": "jane.doe",
        "socials_sources": ["https://county.gov/doe", "https://janedoe.com"],
    }}
    assert errors == [
        "john-roe: not handles: facebook 'https://facebook.com/roe'",
        "ann-lee: no such person",
        "max-poe: no `sources` linking their accounts",
    ]
