"""Immutable records shared by every stage of the pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Optional, Tuple

# A requirement is a set of alternatives: knowing any one of them satisfies it.
# "Python or R, and SQL" becomes ({"Python", "R"}, {"SQL"}).
Requirement = FrozenSet[str]


@dataclass(frozen=True)
class Job:
    """A posting as published, before any analysis."""

    company: str
    title: str
    location: str
    url: str
    description: str  # HTML or plain text


@dataclass(frozen=True)
class AnalyzedJob:
    """A posting reduced to what matters for matching."""

    company: str
    title: str
    locations: Tuple[str, ...]
    url: str
    required: Tuple[Requirement, ...]
    preferred: FrozenSet[str]
    level: str
    min_years: Optional[int]
    min_degree: Optional[str]
    conditions: Tuple[str, ...] = ()  # warnings about what skills cannot fix


@dataclass(frozen=True)
class Step:
    """One recommended skill and what learning it changes."""

    skill: str
    unlocked: Tuple[int, ...]  # indexes into the job list
    total_ready: int
    demand: int  # jobs that ask for this skill or one it covers
    covers: Tuple[str, ...]  # new skills that come with it: RAG brings LLMs
