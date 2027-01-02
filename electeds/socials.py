"""People's accounts elsewhere (`people.yml`'s `x`, `bluesky`, …): the handles each platform takes, and those their
Wikidata items and the congress-legislators project list."""

from __future__ import annotations

import re

# In the order a person's page lists them (`src/socials.ts` makes their URLs).
PLATFORMS = ("x", "bluesky", "instagram", "facebook", "threads", "tiktok", "youtube", "linkedin")
HANDLE = {
    "x": r"[A-Za-z0-9_]{1,15}",
    "bluesky": r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+",  # a domain: `name.bsky.social`, `their.site`
    "instagram": r"[A-Za-z0-9._]{1,30}",
    "facebook": r"[A-Za-z0-9.-]{1,100}",  # a page's name, or a profile's number
    "threads": r"[A-Za-z0-9._]{1,30}",
    "tiktok": r"[A-Za-z0-9._]{2,24}",
    "youtube": r"UC[A-Za-z0-9_-]{22}|@[A-Za-z0-9._-]{3,30}",  # a channel's id, or its @handle
    "linkedin": r"[A-Za-z0-9%_-]{3,100}",  # a profile's, after `linkedin.com/in/`
}
# Wikidata's property for each, then any fallback (YouTube: the channel's id, else its @handle).
WIKIDATA = {
    "x": ("P2002",), "bluesky": ("P12361",), "instagram": ("P2003",), "facebook": ("P2013",), "threads": ("P11892",),
    "tiktok": ("P7085",), "youtube": ("P2397", "P11245"), "linkedin": ("P6634",),
}
END_TIME = "P582"
# congress-legislators' `legislators-social-media.json`: its key for each.
CONGRESS = {"x": "twitter", "bluesky": "bluesky", "instagram": "instagram", "facebook": "facebook", "youtube": "youtube_id"}

Socials = dict[str, list[str]]


def valid(platform: str, handle: str) -> bool:
    return re.fullmatch(HANDLE[platform], handle) is not None


def _current(e: dict, prop: str) -> list[str]:
    """A property's values on a Wikidata item, the preferred ones if any, leaving out deprecated and ended ones."""
    claims = [
        c for c in e.get("claims", {}).get(prop, [])
        if c.get("rank") != "deprecated" and "datavalue" in c["mainsnak"] and END_TIME not in c.get("qualifiers", {})
    ]
    preferred = [c for c in claims if c.get("rank") == "preferred"]
    return [str(c["mainsnak"]["datavalue"]["value"]) for c in preferred or claims]


def from_wikidata(e: dict) -> Socials:
    out: Socials = {}
    for platform, props in WIKIDATA.items():
        for prop in props:
            if handles := _current(e, prop):
                out[platform] = [f"@{h}" if prop == "P11245" else h for h in handles]
                break
    return out


def from_congress(social: dict) -> Socials:
    return {p: [str(social[k])] for p, k in CONGRESS.items() if social.get(k)}


def merge(old: Socials, new: Socials) -> Socials:
    """`old`'s handles, then `new`'s they don't have (handles' case aside), in `PLATFORMS` order."""
    out: Socials = {}
    for p in PLATFORMS:
        have = list(old.get(p, []))
        have += [h for h in new.get(p, []) if h.lower() not in {x.lower() for x in have}]
        if have:
            out[p] = have
    return out
