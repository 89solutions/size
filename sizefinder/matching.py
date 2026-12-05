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
# Words that say who a product is for. Matched as whole words, so "men" never
# matches inside "women".
DEPT_WORDS = {
    "men": {"men", "mens", "man", "mans", "gents", "gent", "male"},
    "women": {"women", "womens", "woman", "womans", "ladies", "lady", "wmns", "female"},
    "kids": {"kids", "kid", "child", "children", "childrens", "childs", "junior", "juniors", "jnr", "jr",
             "youth", "infant", "infants", "toddler", "toddlers", "boys", "girls", "baby", "babies"},
}
ADULT_WORDS = {"unisex", "adult", "adults"}
DEPT_LABEL = {"men": "men's", "women": "women's", "kids": "children's"}

_STOP = {"the", "and", "for", "with", "in", "of", "a", "shoes", "shoe", "boot", "boots",
         *ADULT_WORDS, *(w for ws in DEPT_WORDS.values() for w in ws)}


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


def normalize_department(text: str | None) -> str | None:
    """'Mens', "men's", 'ladies', 'children' ... -> 'men' / 'women' / 'kids' (None = any)."""
    if not text:
        return None
    found = departments(text)
    return next(iter(found)) if len(found) == 1 else None


def departments(text: str | None, title: bool = False) -> set[str]:
    """Which departments a piece of text names. Adds 'adult' for unisex/adult."""
    toks = set(words(text))
    found = {d for d, ws in DEPT_WORDS.items() if toks & ws}
    if title and "j" in toks:  # e.g. Dr Martens "1460 J" = junior
        found.add("kids")
    if toks & ADULT_WORDS:
        found.add("adult")
    return found


def department_matches(wanted: str | None, title: str | None, extra: str | None = None) -> bool | None:
    """True/False if the listing says who it's for; None if it doesn't say.

    Checks the title/URL first, then weaker hints such as tags. Unisex products
    match men's and women's; a listing naming several departments matches each.
    """
    if not wanted:
        return True
    for text, is_title in ((title, True), (extra, False)):
        found = departments(text, title=is_title)
        if not found:
            continue
        if wanted in found:
            return True
        if "adult" in found:
            return wanted != "kids"
        if found & set(DEPT_WORDS):
            return False
    return None
