"""Read a CV into a profile file, and load that file back safely."""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import AbstractSet, FrozenSet, Iterable, List

from meftah.extract import skills_in_text
from meftah.level import DEGREES, LEVELS
from meftah.sources import DataError
from meftah.taxonomy import Taxonomy

DEFAULT_DEGREE = "bachelor"
DEFAULT_LEVELS = ("intern", "junior")


@dataclass(frozen=True)
class Profile:
    """What a person knows and which jobs they are looking for."""

    skills: FrozenSet[str]
    degree: str = DEFAULT_DEGREE
    levels: FrozenSet[str] = frozenset(DEFAULT_LEVELS)
    experience: int = 0  # years of paid work


def read_cv(path: Path) -> str:
    """Return the text of a .pdf, .txt or .md CV."""
    try:
        if path.suffix.lower() == ".pdf":
            return _read_pdf(path)
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise DataError("CV not found: %s" % path) from None
    except UnicodeDecodeError:
        raise DataError("%s is not a text or PDF file" % path) from None


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError:
        raise DataError('Reading PDFs needs an extra package: pip install "meftah[pdf]"') from None
    try:
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    except PyPdfError as error:
        raise DataError("Could not read %s: %s" % (path, error)) from error


def profile_from_cv(path: Path, taxonomy: Taxonomy) -> Profile:
    """Detect skills in a CV; degree and levels start at the student defaults."""
    skills = skills_in_text(read_cv(path), taxonomy)
    if not skills:
        raise DataError("No known skills found in %s. Is it a scanned image?" % path)
    return Profile(frozenset(skills))


def save_profile(profile: Profile, path: Path) -> None:
    """Write a profile as JSON meant to be edited by hand."""
    record = {
        "skills": sorted(profile.skills),
        "degree": profile.degree,
        "experience": profile.experience,
        "levels": [level for level in LEVELS if level in profile.levels],
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_profile(path: Path, taxonomy: Taxonomy) -> Profile:
    """Load and validate a profile. A misspelt skill would silently skew every result."""
    try:
        record = json.loads(path.read_text(encoding="utf-8-sig"))
        degree = record.get("degree", DEFAULT_DEGREE)
        if not isinstance(degree, str):
            raise TypeError("degree must be text")
        experience = record.get("experience", 0)
        if type(experience) is not int or experience < 0:  # True would pass isinstance
            raise ValueError("experience must be a whole number of years, 0 or more")
        profile = Profile(
            frozenset(record["skills"]),
            degree,
            frozenset(record.get("levels", DEFAULT_LEVELS)),
            experience,
        )
    except FileNotFoundError:
        raise DataError("No profile yet. Run: meftah profile YOUR_CV.pdf") from None
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise DataError("%s is not a valid profile: %r" % (path, error)) from error

    problems = _unknown("skill", profile.skills, taxonomy.names)
    problems += _unknown("degree", [profile.degree], DEGREES)
    problems += _unknown("level", profile.levels, LEVELS)
    if problems:
        raise DataError("%s has values Meftah does not know:\n  %s" % (path, "\n  ".join(problems)))
    return profile


def _unknown(kind: str, values: Iterable[str], allowed: AbstractSet[str]) -> List[str]:
    problems = []
    for value in sorted(set(values) - set(allowed), key=str):
        close = difflib.get_close_matches(str(value), allowed, n=1)
        problems.append("%s %r%s" % (kind, value, " (did you mean %r?)" % close[0] if close else ""))
    return problems
