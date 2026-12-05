"""Fuzzy-but-strict matching of sizes, colours and product names."""
from __future__ import annotations

import re
from dataclasses import dataclass

_SYSTEMS = {
    "uk": "uk", "gb": "uk",
    "us": "us", "usa": "us",
    "eu": "eu", "eur": "eu", "fr": "eu", "it": "eu", "de": "eu",
    "au": "au", "jp": "jp", "cm": "cm", "mx": "mx",
}
_SYS_RE = "|".join(sorted(_SYSTEMS, key=len, reverse=True))
_NUM_RE = r"\d{1,2}(?:\s*(?:[.,]5|1/2|½))?"
_SIZE_RE = re.compile(
    rf"(?<![\w.])(?:({_SYS_RE})\s*[:.\-]?\s*)?({_NUM_RE})(?:\s*({_SYS_RE})\b)?(?![\d/])",
    re.IGNORECASE,
)
_LETTER_SIZES = ["xxs", "xs", "s", "m", "l", "xl", "xxl", "xxxl", "2xl", "3xl", "4xl"]


@dataclass(frozen=True)
class SizeToken:
    system: str | None  # "uk", "us", "eu", ... or None if unlabelled
    value: str          # "12", "12.5", "xl"


def _num(s: str) -> str:
    s = s.replace(" ", "").replace(",", ".").replace("1/2", ".5").replace("½", ".5")
    s = s.replace("..", ".")
    f = float(s)
    return str(int(f)) if f.is_integer() else str(f)


def parse_sizes(text: str | None) -> list[SizeToken]:
    """Pull every size mentioned in a label like 'UK 12 / EU 47 / US 13'."""
    if not text:
        return []
    t = text.strip().lower()
    if t in _LETTER_SIZES:
        return [SizeToken(None, t)]
    out = []
    for m in _SIZE_RE.finditer(t):
        sys = m.group(1) or m.group(3)
        try:
            out.append(SizeToken(_SYSTEMS.get(sys.lower()) if sys else None, _num(m.group(2))))
        except ValueError:
            continue
    return out


def size_matches(wanted: str, label: str | None) -> bool:
    """True if a variant label offers the wanted size.

    "12" matches "12", "UK 12", "UK12 / EU47" but not "12.5" or "EU 12".
    "UK 12" matches "12" (unlabelled) but not "US 12".
    """
    want = parse_sizes(wanted)
    if not want or not label:
        return False
    w = want[0]
    have = parse_sizes(label)
    for h in have:
        if h.value != w.value:
            continue
        if w.system is None:
            # Unlabelled wish: accept unlabelled or UK/US labels; EU numbers are a
            # different range anyway, so a bare "12" never means EU 12 for shoes.
            if h.system in (None, "uk", "us"):
                return True
        elif h.system in (None, w.system):
            return True
    return False


_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "and", "for", "with", "in", "of", "a", "mens", "men", "womens", "women",
         "unisex", "shoes", "shoe", "boot", "boots"}


def words(text: str | None) -> list[str]:
    return _WORD.findall((text or "").lower().replace("'", ""))


def colour_matches(wanted: str | None, *texts: str | None) -> bool | None:
    """True/False if colour words are present/absent; None if nothing to check against."""
    if not wanted:
        return True
    want = [w for w in words(wanted) if w not in _STOP]
    hay = " ".join(t for t in texts if t)
    if not hay.strip():
        return None
    have = set(words(hay))
    return all(w in have for w in want)


def query_terms(product: str) -> list[str]:
    return [w for w in words(product) if w not in _STOP]


def product_score(product: str, *texts: str | None) -> float:
    """Fraction of the query's significant words present in the given texts."""
    terms = query_terms(product)
    if not terms:
        return 1.0
    have = set(words(" ".join(t for t in texts if t)))
    # tolerate plurals / possessives ("martens" vs "marten", "docs")
    def hit(t: str) -> bool:
        return t in have or t.rstrip("s") in have or (t + "s") in have
    return sum(hit(t) for t in terms) / len(terms)
