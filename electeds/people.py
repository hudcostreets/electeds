"""Edit `data/people.yml` in place: one `id:` line per person, sorted, then `  key: value` lines in `PERSON_ATTRS` order.
Comments and the lines not edited are kept as they are."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

import yaml

from electeds.seeds import PERSON_ATTRS

PERSON_LINE = re.compile(r"^([a-z0-9-]+):\s*$")
ATTR_LINE = re.compile(r"^  ([a-z_]+): ")


def scalar(value: str | list[str]) -> str:
    """`value` as a YAML scalar (or a list, as a flow sequence) on one line, quoted only if it has to be."""
    out = yaml.safe_dump([value], default_flow_style=True, allow_unicode=True, width=1_000_000).strip()
    assert out.startswith("[") and out.endswith("]"), out
    return out[1:-1]


def update(path: Path, updates: Mapping[str, Mapping[str, str | list[str] | None]]) -> None:
    """Set attributes of people in `people.yml`; `None` removes one. Adds anyone not there yet, in id order."""
    lines = path.read_text().splitlines(keepends=True)
    order = {k: i for i, k in enumerate(PERSON_ATTRS)}
    for person_id, attrs in sorted(updates.items()):
        if unknown := set(attrs) - set(order):
            raise ValueError(f"{person_id}: unknown attributes {sorted(unknown)}")
        starts = [i for i, line in enumerate(lines) if PERSON_LINE.match(line)]
        at = next((i for i in starts if PERSON_LINE.match(lines[i])[1] == person_id), None)
        if at is None:
            at = next((i for i in starts if PERSON_LINE.match(lines[i])[1] > person_id), len(lines))
            lines[at:at] = [f"{person_id}:\n"]
        end = at + 1
        while end < len(lines) and lines[end].startswith("  "):
            end += 1
        block = lines[at + 1:end]
        for key, value in attrs.items():
            i = next((j for j, line in enumerate(block) if (m := ATTR_LINE.match(line)) and m[1] == key), None)
            if value is None:
                if i is not None:
                    del block[i]
                continue
            line = f"  {key}: {scalar(value)}\n"
            if i is not None:
                block[i] = line
            else:
                pos = next((j for j, l in enumerate(block) if (m := ATTR_LINE.match(l)) and order.get(m[1], 0) > order[key]), len(block))
                block.insert(pos, line)
        if block:
            lines[at + 1:end] = block
        else:  # nothing left to say about them
            del lines[at:end]
    path.write_text("".join(lines))
