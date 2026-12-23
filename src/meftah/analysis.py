"""Combine extraction and level detection, and decide which jobs suit a person."""

from __future__ import annotations

from dataclasses import replace
from typing import AbstractSet, Dict, Iterable, List, Tuple

from meftah.conditions import find_conditions
from meftah.extract import extract_requirements
from meftah.level import DEGREES, infer_level, min_degree, min_years
from meftah.models import AnalyzedJob, Job
from meftah.taxonomy import Taxonomy


def analyze_job(job: Job, taxonomy: Taxonomy) -> AnalyzedJob:
    """Extract everything needed for matching from one posting."""
    found = extract_requirements(job.description, taxonomy, job.company)
    years = min_years(found.required_lines)
    return AnalyzedJob(
        company=job.company,
        title=job.title,
        locations=(job.location,) if job.location else (),
        url=job.url,
        required=found.required,
        preferred=found.preferred,
        level=infer_level(job.title, years),
        min_years=years,
        min_degree=min_degree(job.title, found.required_lines),
        conditions=find_conditions(job.title, job.description),
    )


def analyze_jobs(jobs: Iterable[Job], taxonomy: Taxonomy) -> List[AnalyzedJob]:
    """Analyze postings, merging one opening listed in several cities.

    Without merging, a role advertised in ten offices would count as ten jobs
    unlocked and dominate the recommendation.
    """
    merged: Dict[Tuple[str, str, frozenset], AnalyzedJob] = {}
    for job in jobs:
        analyzed = analyze_job(job, taxonomy)
        key = (analyzed.company, analyzed.title.lower(), frozenset(analyzed.required))
        first = merged.get(key)
        if first is None:
            merged[key] = analyzed
        else:
            locations = tuple(dict.fromkeys(first.locations + analyzed.locations))
            conditions = tuple(dict.fromkeys(first.conditions + analyzed.conditions))
            merged[key] = replace(first, locations=locations, conditions=conditions)
    return list(merged.values())


def title_may_fit(title: str, levels: AbstractSet[str]) -> bool:
    """Return False when the title alone rules a job out, so its text need not be read."""
    level = infer_level(title, None)
    return level == "unspecified" or level in levels


def is_eligible(job: AnalyzedJob, degree: str, levels: AbstractSet[str], experience: int) -> bool:
    """Return whether level, degree and years of paid experience fit, regardless of skills."""
    has_degree = job.min_degree is None or DEGREES.index(job.min_degree) <= DEGREES.index(degree)
    has_experience = job.min_years is None or job.min_years <= experience
    return has_degree and has_experience and job.level in levels
