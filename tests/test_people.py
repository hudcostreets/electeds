from electeds import people
from electeds.cli import name_variants

BEFORE = """\
# Other databases' ids for people in the seeds.
adam-hamawy:
  wikidata: Q138845735
  photo_url: https://example.org/a.jpg
craig-guy:
  ballotpedia: Craig_Guy
  photo_crop: [1, 2, 4, 5]  # a comment, kept
"""


def test_update(tmp_path):
    path = tmp_path / "people.yml"
    path.write_text(BEFORE)
    people.update(path, {
        "adam-hamawy": {"wikipedia": "Adam Hamawy", "ballotpedia": "Adam_Hamawy"},
        "craig-guy": {"ballotpedia": None, "wikidata": "Q136746418"},
        "bea-new": {"wikipedia": "Bea: A Title"},
        "zed-last": {"wikidata": "Q1"},
    })
    assert path.read_text() == """\
# Other databases' ids for people in the seeds.
adam-hamawy:
  ballotpedia: Adam_Hamawy
  wikidata: Q138845735
  wikipedia: Adam Hamawy
  photo_url: https://example.org/a.jpg
bea-new:
  wikipedia: 'Bea: A Title'
craig-guy:
  wikidata: Q136746418
  photo_crop: [1, 2, 4, 5]  # a comment, kept
zed-last:
  wikidata: Q1
"""


def test_update_removes_empty(tmp_path):
    path = tmp_path / "people.yml"
    path.write_text(BEFORE)
    people.update(path, {"adam-hamawy": {"wikidata": None, "photo_url": None}})
    assert path.read_text() == """\
# Other databases' ids for people in the seeds.
craig-guy:
  ballotpedia: Craig_Guy
  photo_crop: [1, 2, 4, 5]  # a comment, kept
"""


def test_name_variants():
    assert [name_variants(n) for n in ('William "Bill" O\'Dea', "Albert J. Cifelli", "Ruben Ramos Jr.", "Carol Jean Doyle")] == [
        ["William O'Dea", "Bill O'Dea"],
        ["Albert J. Cifelli", "Albert Cifelli"],
        ["Ruben Ramos Jr.", "Ruben Ramos"],
        ["Carol Jean Doyle"],
    ]
