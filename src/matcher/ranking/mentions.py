"""Ignore skills that a resume names but does not claim.

"The analysts used SQL; I typed forms" and "I want to learn Docker" both name a skill the
person has not used. The rules follow the labeling rubric of the golden set, and only fire on
clear wording: an unclear mention still counts, because hiding a real skill is the worse error.
They remove one mention, not the skill, so the same skill named elsewhere still counts.
"""

import re

# Where a clause stops. A comma alone does not, or "learn SQL, Docker and Git" would be cut.
_CLAUSE = r"(?:(?!\s(?:but|while|whereas|after|because|since|and\s+I|although)\b)[^.!?;\n]){0,200}"

_WISH = rf"\b(?:want|like|love|hope|hoping|plan|planning|eager|keen|wish)\s+to\s+(?:learn|study)\b{_CLAUSE}"
_INTEREST = rf"\binterested\s+in\s+learning\b{_CLAUSE}"
# "I have not used Java since 2015" does claim Java, so "since" and the like switch this off.
_NOT_USED = (
    r"(?:\bnever|\bnot|n['’]t)\s+(?:yet\s+)?(?:used|worked\s+(?:with|in)|learned)\b"
    rf"(?![^.!?;\n]{{0,200}}\b(?:since|recently|lately|only|just)\b){_CLAUSE}"
)
_NO_EXPERIENCE = (
    r"\bno\s+(?:[^\s.!?;,]+\s+){1,4}?(?:experience|knowledge)\b"
    rf"|\bno\s+(?:experience|knowledge)\s+(?:with|in|of)\b{_CLAUSE}"
)
# Someone else's tools, set against what "I" did. "Our team used Python; I ..." is left alone,
# because the person may well be part of that team. "Our data team" names another one.
_OTHERS = (
    r"\b(?:"
    r"(?:the|our|their|another)\s+(?:[^\s.!?;,]+\s+){1,3}?(?:team|department|group)"
    r"|(?:the|our|their|other)\s+(?:[^\s.!?;,]+\s+){0,3}?"
    r"(?:engineers|developers|analysts|scientists|colleagues|teams|contractors)"
    r")\s+(?:used|use|uses|worked\s+(?:in|with)|relied\s+on)\b"
    r"[^.!?;\n]{0,200}?(?=(?:;|,?\s+(?:while|whereas|but))\s+I\b)"
)
_NEIGHBOURS = r"\b(?:next\s+to|alongside)\s+(?:the|our|a)\s+(?:[^\s.!?;,]+\s+){1,3}?team\b"

_UNCLAIMED = re.compile(
    "|".join((_WISH, _INTEREST, _NOT_USED, _NO_EXPERIENCE, _OTHERS, _NEIGHBOURS)), re.IGNORECASE
)


def drop_unclaimed(text: str) -> str:
    """Return ``text`` without the clauses that name a skill the person has not used."""
    return _UNCLAIMED.sub(" ", text)
