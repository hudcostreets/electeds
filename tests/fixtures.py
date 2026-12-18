"""Seed files shared by the tests."""

from pathlib import Path
from textwrap import dedent

STATE = """\
    area:
      id: '34'
      kind: state
      name: New Jersey
"""

COUNTY = """\
    area:
      id: '34017'
      kind: county
      name: Hudson County
      parent: '34'
    as_of: 2026-12-16
    sources:
    - https://example.gov/board
    areas:
    - id: 34017-commissioner-district-5
      kind: commissioner_district
      name: Hudson County Commissioner District 5
      boundary_current: true
    offices:
    - id: 34017-commissioner
      type: county_commissioner
      name: Hudson County Board of County Commissioners
      seats:
      - id: district-5
        label: District 5
        area: 34017-commissioner-district-5
      - id: at-large
        label: At-large
        members: 2
      terms:
      - name: Anthony L. Romano
        seat: district-5
        party: D
        end: 2027-01-01
        roles:
        - role: director
          title: Chair
          end: 2027-01-01
      - name: Ron Bautista
        seat: district-5
        party: D
        start: 2027-01-01
        sources:
        - https://example.gov/results
      - name: Fanny Cedeño
        seat: at-large
        party: D
        basis: secondary
    - id: 34017-sheriff
      type: sheriff
      name: Hudson County Sheriff
      terms:
      - name: James M. Davis
        party: D
        start: 2026-01-01
"""


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(text))
    return root
