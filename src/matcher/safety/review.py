"""Flags that tell a human reviewer to read a resume before trusting its score.

A flag never changes the score. It is a hint and not proof of cheating, so it must not be used
to reject anyone automatically.
"""

from matcher.safety.guardrails import sanitize
from matcher.taxonomy.normalizer import count_mentions

# The synthetic and golden resumes stay far below both (see tests/test_red_team.py).
MAX_MENTIONS_PER_SKILL = 15
MAX_DISTINCT_SKILLS = 40


def review_flags(resume_text: str) -> list[str]:
    """Return the sorted names of everything suspicious in a resume.

    - ``keyword_stuffing``: one skill repeated too often, or too many different skills
    - ``no_recognized_skills``: nothing to score, for example a resume that is not in English
    - ``hidden_unicode``, ``instruction_override`` and the other kinds from ``sanitize``
    """
    flags = set(sanitize(resume_text).flags)
    mentions = count_mentions(resume_text)
    if not mentions:
        flags.add("no_recognized_skills")
    elif max(mentions.values()) > MAX_MENTIONS_PER_SKILL or len(mentions) > MAX_DISTINCT_SKILLS:
        flags.add("keyword_stuffing")
    return sorted(flags)
