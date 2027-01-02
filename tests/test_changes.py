import os
import subprocess
from pathlib import Path
from textwrap import dedent

from electeds.changes import Change, Commit, diff, history
from electeds.seeds import Seeds, load_texts
from electeds.sql import TABLES, render
from fixtures import COUNTY, STATE, write

# Cedeño leaves on 2026-12-20 and Jane Doe takes her at-large seat; District 5's lines are
# now stale; the Chair is retitled.
COUNTY_2 = (
    COUNTY
    .replace("      boundary_current: true\n", "      boundary_current: false\n")
    .replace("        basis: secondary\n", "        basis: secondary\n        end: 2026-12-20\n")
    .replace(
        "    - id: 34017-sheriff\n",
        "      - name: Jane Doe\n        seat: at-large\n        party: R\n        start: 2026-12-20\n    - id: 34017-sheriff\n",
    )
    .replace("          title: Chair\n", "          title: Director\n")
)


def seeds(county: str) -> Seeds:
    return load_texts({"34/counties/017-hudson.yml": dedent(county), "34/state.yml": dedent(STATE)})


def test_diff():
    assert diff(seeds(COUNTY), seeds(COUNTY_2), "abc") == [
        Change("abc", "changed", "area", "34017-commissioner-district-5", "34017-commissioner-district-5", None, {
            "boundary_current": [True, False],
        }),
        Change("abc", "added", "person", "jane-doe", None, "jane-doe", {
            "name": "Jane Doe", "last_name": None, "bioguide_id": None, "ballotpedia": None, "wikidata": None,
            "wikipedia": None,
            "photo_url": None, "photo_source": None, "photo_credit": None, "photo_license": None, "notes": None,
        }),
        Change("abc", "changed", "term", "34017-commissioner-at-large/fanny-cedeno", "34017", "fanny-cedeno", {
            "end_date": [None, "2026-12-20"],
        }),
        Change("abc", "added", "term", "34017-commissioner-at-large/jane-doe", "34017", "jane-doe", {
            "person_id": "jane-doe", "seat_id": "34017-commissioner-at-large", "party": "R",
            "start_date": "2026-12-20", "end_date": None, "observed_on": None,
            "basis": "official", "notes": None, "sources": ["https://example.gov/board"],
        }),
        Change("abc", "changed", "role", "34017-commissioner/anthony-l-romano/director", "34017", "anthony-l-romano", {
            "title": ["Chair", "Director"],
        }),
    ]


def test_diff_identical():
    assert diff(seeds(COUNTY), seeds(COUNTY), "abc") == []


def commit(repo: Path, subject: str, date: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", subject], cwd=repo, check=True, env=env)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def test_history(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    write(tmp_path, {"data/34/state.yml": STATE, "data/34/counties/017-hudson.yml": COUNTY})
    sha1 = commit(tmp_path, "Add Hudson", "2026-12-16T12:00:00Z")
    write(tmp_path, {"README.md": "Not seeds\n"})
    commit(tmp_path, "Docs", "2026-12-17T12:00:00Z")
    write(tmp_path, {"data/34/counties/017-hudson.yml": COUNTY.replace("        basis: secondary\n", "        basis: secondary\n        end: 2026-12-20\n")})
    sha3 = commit(tmp_path, "Cedeño leaves", "2026-12-18T07:00:00-05:00")

    commits, changes = history(tmp_path / "data")
    assert commits == [
        Commit(sha1, "2026-12-16T12:00:00Z", "Add Hudson"),
        Commit(sha3, "2026-12-18T12:00:00Z", "Cedeño leaves"),
    ]
    assert [(c.sha, c.op, c.entity, c.key) for c in changes] == [
        (sha1, "added", "area", "34"),
        (sha1, "added", "area", "34017"),
        (sha1, "added", "area", "34017-commissioner-district-5"),
        (sha1, "added", "office", "34017-commissioner"),
        (sha1, "added", "office", "34017-sheriff"),
        (sha1, "added", "seat", "34017-commissioner-at-large"),
        (sha1, "added", "seat", "34017-commissioner-district-5"),
        (sha1, "added", "seat", "34017-sheriff"),
        (sha1, "added", "person", "anthony-l-romano"),
        (sha1, "added", "person", "fanny-cedeno"),
        (sha1, "added", "person", "james-m-davis"),
        (sha1, "added", "person", "ron-bautista"),
        (sha1, "added", "term", "34017-commissioner-at-large/fanny-cedeno"),
        (sha1, "added", "term", "34017-commissioner-district-5/anthony-l-romano"),
        (sha1, "added", "term", "34017-commissioner-district-5/ron-bautista"),
        (sha1, "added", "term", "34017-sheriff/james-m-davis"),
        (sha1, "added", "role", "34017-commissioner/anthony-l-romano/director"),
        (sha3, "changed", "term", "34017-commissioner-at-large/fanny-cedeno"),
    ]


def test_render_changelog():
    commits = [Commit("abc", "2026-12-17T00:00:00Z", "Cedeño leaves")]
    changes = [Change("abc", "changed", "term", "s/fanny-cedeno", "34017", "fanny-cedeno", {"end_date": [None, "2026-12-20"]})]
    lines = render(Seeds(), "", commits, changes).split("\n")
    assert lines[len(TABLES) + 4:] == [  # after a header, the drops, the (empty) schema and clearing `load_meta`
        "INSERT INTO commits (sha, date, subject) VALUES",
        "('abc', '2026-12-17T00:00:00Z', 'Cedeño leaves');",
        "INSERT INTO changes (id, sha, op, entity, key, area_id, person_id, fields) VALUES",
        """(1, 'abc', 'changed', 'term', 's/fanny-cedeno', '34017', 'fanny-cedeno', '{"end_date":[null,"2026-12-20"]}');""",
        "",
    ]
