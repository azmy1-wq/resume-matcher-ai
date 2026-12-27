"""Find skills in free text and map every spelling to one canonical ID.

>>> extract_skills("NodeJS, Vue 3, C++, sklearn")["canonical_skills"]
['cpp', 'nodejs', 'scikit-learn', 'vue']
"""

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

TAXONOMY_PATH = Path(__file__).parents[3] / "data" / "taxonomy.json"
MAX_TEXT_CHARS = 50_000  # anything after this is not read, so one huge text cannot stall a caller

# A skill may not touch a letter, digit, "_", "+" or "#", so "Go" is not found in "Google"
# or "Java" in "JavaScript". \w also covers accents ("Go" is not in "Goût").
# On the right, a dot only blocks when a letter follows: "Node" is not found in "Node.ts",
# but "I know Python." and "Python3.11" still match.
LEFT_EDGE = r"(?<![\w+#.])"
RIGHT_EDGE = r"(?![\w+#]|\.[^\W\d])"

# Aliases that are also everyday words. Capitalised ("Go") they count anywhere. In lower
# case they count only as a list item ("python, go") or right after a word like "with".
EVERYDAY_WORDS = {"excel", "go", "node", "r", "rails", "react", "rust", "spark", "swift"}
_WORD_BEFORE = re.compile(r"\b(?:in|with|using|know)[ \t]+$", re.IGNORECASE)
_ITEM_BEFORE = re.compile(
    r"(?:^|[\n,;:/|()\[\]•·*&]|(?:^|\s)[-–—]|\b(?:and|or))[ \t]*$",
    re.IGNORECASE,
)
_ITEM_AFTER = re.compile(r"[ \t]*(?:$|[\n.,;:/|()\[\]•·*&]|[-–—]\s|(?:and|or)\b)", re.IGNORECASE)

# Text that contains a skill's spelling but never means the skill.
_NOT_SKILLS = re.compile(
    r"""
      https?://[^\s,;|)]+
    | (?<![\w.+-]) [\w.+-]+ @ [\w.-]+                         # email address
    | (?<![\w.-]) [\w.-]+ \. (?:com|org) / [^\s,;|)]*         # github.com/jane/python-app
    | \b go [ -] (?:to[ -]market | live | getter | the\ extra\ mile | above | beyond | further) \b
    | \b go-to \b
    | \b (?:come\ and | on\ the) \ go \b
    | \b r \s? & \s? d \b                                     # R&D
    | \b r-squared \b
    | \b excel \ at \b
    | \b react \ (?:quickly | calmly | fast) \b
    | (?-i: (?:^ | \b[A-Z][a-z]+\ ) R\. (?=\ ?[A-Z]) )        # initials: "Jane R. Doe"
    """,
    re.IGNORECASE | re.MULTILINE | re.VERBOSE,
)


def load_taxonomy(path: Path = TAXONOMY_PATH) -> dict[str, str]:
    """Read ``{canonical: [aliases]}`` and return ``{alias: canonical}``."""
    lookup: dict[str, str] = {}
    for canonical, aliases in json.loads(path.read_text(encoding="utf-8")).items():
        for alias in aliases:
            owner = lookup.setdefault(_key(alias), canonical)
            if owner != canonical:
                raise ValueError(f"alias {alias!r} belongs to both {owner!r} and {canonical!r}")
    return lookup


def extract_skills(text: str | None) -> dict[str, list[str]]:
    """Return the skills mentioned in ``text``. ``None`` counts as an empty text.

    ``canonical_skills`` holds unique IDs and ``matched_aliases`` the unique spellings as
    written in the text. Both are sorted, so the same text always gives the same result.
    """
    canonical: set[str] = set()
    aliases: set[str] = set()
    for skill, alias in _mentions(text):
        canonical.add(skill)
        aliases.add(" ".join(alias.split()))
    return {
        "canonical_skills": sorted(canonical),
        "matched_aliases": sorted(aliases, key=lambda a: (a.lower(), a)),
    }


def count_mentions(text: str | None) -> Counter[str]:
    """Return how many times ``text`` names each skill, whatever the spelling."""
    return Counter(skill for skill, _ in _mentions(text))


def _mentions(text: str | None) -> Iterator[tuple[str, str]]:
    """Yield ``(canonical ID, spelling as written)`` for every skill named in ``text``."""
    lookup, pattern = _matcher()
    text = _NOT_SKILLS.sub("\0", unicodedata.normalize("NFKC", (text or "")[:MAX_TEXT_CHARS]))
    for match in pattern.finditer(text):
        key = _key(match.group())
        if key not in EVERYDAY_WORDS or _is_used_as_skill(text, match):
            yield lookup[key], match.group()


def _key(alias: str) -> str:
    """Lowercase, and treat "power-bi", "power  bi" and "power bi" as the same spelling."""
    return re.sub(r"\s+|-", " ", alias.lower())


@lru_cache(maxsize=1)
def _matcher() -> tuple[dict[str, str], re.Pattern[str]]:
    lookup = load_taxonomy()
    # Longest first, so "React Native" wins over "React" and "SQL Server" over "SQL".
    ordered = sorted(lookup, key=lambda a: (-len(a), a))
    options = "|".join(r"(?:\s+|-)".join(map(re.escape, a.split(" "))) for a in ordered)
    return lookup, re.compile(f"{LEFT_EDGE}(?:{options}){RIGHT_EDGE}", re.IGNORECASE)


def _is_used_as_skill(text: str, match: re.Match[str]) -> bool:
    if match.group()[0].isupper():
        return True
    before = text[max(0, match.start() - 20) : match.start()]
    if _WORD_BEFORE.search(before):
        return True
    return bool(_ITEM_BEFORE.search(before) and _ITEM_AFTER.match(text, match.end()))
