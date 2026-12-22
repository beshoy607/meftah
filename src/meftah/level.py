"""Read seniority, years of experience and degree from a posting."""

from __future__ import annotations

import re
from typing import Iterable, Optional, Sequence

LEVELS = ("intern", "junior", "mid", "senior", "unspecified")
DEGREES = ("bachelor", "master", "phd")

JUNIOR_MAX_YEARS = 2
MID_MAX_YEARS = 4

_INTERN = re.compile(r"\b(?:intern|interns|internship|working student|trainee|apprentice|co-op)\b", re.I)
_SENIOR = re.compile(
    r"\b(?:senior|sr|(?<!technical )staff|principal|lead(?! gen)|"
    r"manager|director|head|vp|architect|distinguished|fellow)\b",
    re.I,
)
_JUNIOR = re.compile(
    r"\b(?:junior|jr|new grad(?:uate)?|graduate|entry[ -]level|early career|university grad|associate)\b",
    re.I,
)
_YEARS = re.compile(
    r"(?<![\d.])(\d{1,2})(?:\.\d+)?\s*(?:\+|(?:-|–|to)\s*\d{1,2}(?:\.\d+)?\s*\+?)?\s*"
    r"(?:years?|yrs?)\b(?!\s+(?:ago|old|of age))",
    re.I,
)
_EXPERIENCE = re.compile(r"experience|background|\bin\b|\bwith\b|working", re.I)

_DEGREE_PATTERNS = {
    "bachelor": re.compile(r"bachelor|undergrad|\b(?:BS|B\.S\.?|BSc|B\.Sc\.?|BA|B\.A\.?)(?!\w)", re.I),
    "master": re.compile(
        r"\bmaster[’']?s\b|\bmaster (?:of|degree)|\bMSc\b|\bM\.Sc?\.?|"
        r"(?-i:\bMS\b)(?! (?:office|excel|sql|word|teams|azure|access|project))",
        re.I,
    ),
    "phd": re.compile(r"\bph\.?\s?d\b|doctora", re.I),
}


def infer_level(title: str, years: Optional[int]) -> str:
    """Classify a posting, trusting the title over the stated years."""
    if _INTERN.search(title):
        return "intern"
    if _SENIOR.search(title):
        return "senior"
    if _JUNIOR.search(title):
        return "junior"
    if years is None:
        return "unspecified"
    if years <= JUNIOR_MAX_YEARS:
        return "junior"
    return "mid" if years <= MID_MAX_YEARS else "senior"


def min_years(lines: Iterable[str]) -> Optional[int]:
    """Return the experience needed to satisfy every line.

    Alternatives within a line ("5+ years, or 3+ with a Master's") take the
    lowest number; separate lines must all hold, so the highest one wins.
    """
    per_line = [
        min(int(number) for number in _YEARS.findall(line))
        for line in lines
        if _YEARS.search(line) and _EXPERIENCE.search(line)
    ]
    return max(per_line) if per_line else None


def min_degree(title: str, lines: Sequence[str]) -> Optional[str]:
    """Return the lowest degree accepted; a degree in the title overrides the body."""
    return _lowest_degree(title) or _lowest_degree("\n".join(lines))


def _lowest_degree(text: str) -> Optional[str]:
    return next((d for d in DEGREES if _DEGREE_PATTERNS[d].search(text)), None)
