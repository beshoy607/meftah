"""Choose which skills to learn, in which order, to unlock the most jobs."""

from __future__ import annotations

from typing import AbstractSet, Iterable, List, Mapping, NamedTuple, Sequence, Tuple

from meftah.models import AnalyzedJob, Step
from meftah.taxonomy import Taxonomy

DEFAULT_THRESHOLD = 0.75
DEFAULT_STEPS = 5
# Recommend "SQL" rather than "PostgreSQL" when SQL alone gets at least this share of the jobs.
FOUNDATION_SHARE = 0.6


def coverage(job: AnalyzedJob, known: AbstractSet[str]) -> float:
    """Return the share of requirements met, from 0 to 1."""
    if not job.required:
        return 0.0
    return sum(1 for group in job.required if group & known) / len(job.required)


def is_ready(job: AnalyzedJob, known: AbstractSet[str], threshold: float = DEFAULT_THRESHOLD) -> bool:
    """Return whether enough requirements are met to be worth applying."""
    return bool(job.required) and coverage(job, known) >= threshold


def plan_skills(
    jobs: Sequence[AnalyzedJob],
    known: AbstractSet[str],
    taxonomy: Taxonomy,
    max_steps: int = DEFAULT_STEPS,
    threshold: float = DEFAULT_THRESHOLD,
) -> Tuple[Step, ...]:
    """Greedily pick the skill that makes the most additional jobs reachable.

    Ties, including rounds where no single skill unlocks anything, are broken by
    progress towards the jobs still out of reach. Without that, a job needing two
    new skills would never be recommended. Greedy is not guaranteed optimal
    because skills can be complementary; `benchmarks/greedy_vs_exact.py` measures the gap.
    """
    current = taxonomy.expand(known)
    steps: List[Step] = []
    for _ in range(max_steps):
        locked = [(i, job) for i, job in enumerate(jobs) if job.required and not is_ready(job, current, threshold)]
        candidates = {
            skill for _, job in locked for group in job.required if not group & current for skill in group
        }
        if not candidates:
            break

        gains = {
            skill: _gain(locked, current, taxonomy.expand(current | {skill}), threshold)
            for skill in candidates | taxonomy.expand(candidates) - current
        }
        skill = _best_skill(gains, taxonomy)
        unlocked = gains[skill].unlocked
        learned = taxonomy.expand(current | {skill}) - current
        current = current | learned
        steps.append(
            Step(
                skill=skill,
                unlocked=unlocked,
                total_ready=sum(1 for job in jobs if is_ready(job, current, threshold)),
                demand=sum(1 for job in jobs if any(learned & group for group in job.required)),
                covers=tuple(sorted(learned - {skill})),
            )
        )
    return tuple(steps)


class _Gain(NamedTuple):
    """What learning one skill would change; `score` orders candidates."""

    unlocked: Tuple[int, ...]
    progress: float

    @property
    def score(self) -> Tuple[int, float]:
        return len(self.unlocked), self.progress


def _best_skill(gains: Mapping[str, _Gain], taxonomy: Taxonomy) -> str:
    """Pick the highest gain, stepping back to a foundation that does most of the work."""

    def best(skills: Iterable[str]) -> str:
        # Alphabetical order on ties keeps results reproducible.
        return min(skills, key=lambda s: (-gains[s].score[0], -gains[s].score[1], s))

    winner = best(gains)
    needed = FOUNDATION_SHARE * len(gains[winner].unlocked)
    foundations = [
        s
        for s in taxonomy.expand({winner}) - {winner}
        if s in gains and gains[s].unlocked and len(gains[s].unlocked) >= needed
    ]
    return best(foundations) if foundations else winner


def _gain(
    locked: Sequence[Tuple[int, AnalyzedJob]],
    before: AbstractSet[str],
    after: AbstractSet[str],
    threshold: float,
) -> _Gain:
    unlocked = tuple(i for i, job in locked if is_ready(job, after, threshold))
    progress = sum(coverage(job, after) - coverage(job, before) for _, job in locked)
    return _Gain(unlocked, round(progress, 9))
