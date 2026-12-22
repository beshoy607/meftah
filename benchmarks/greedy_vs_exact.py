"""Compare the greedy plan with the best possible one, by trying every combination.

Run from a folder that has profile.json and data/jobs.json:
    python benchmarks/greedy_vs_exact.py
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from meftah import sources
from meftah.analysis import analyze_jobs, title_may_fit
from meftah.cli import JOBS_FILE, PROFILE_FILE, _select
from meftah.planner import is_ready, plan_skills
from meftah.profile import load_profile
from meftah.taxonomy import load_taxonomy

MAX_STEPS = 3
CANDIDATES = 30  # exhaustive search over every skill would be far slower and change little


def main() -> None:
    taxonomy = load_taxonomy()
    profile = load_profile(PROFILE_FILE, taxonomy)
    postings = [j for j in sources.load_jobs(JOBS_FILE) if title_may_fit(j.title, profile.levels)]
    jobs = _select(analyze_jobs(postings, taxonomy), profile, None)
    known = taxonomy.expand(profile.skills)
    demand = Counter(s for job in jobs for s in frozenset().union(*job.required) - known)
    candidates = [skill for skill, _ in demand.most_common(CANDIDATES)]

    def ready(skills: tuple) -> int:
        learned = taxonomy.expand(known.union(skills))
        return sum(is_ready(job, learned) for job in jobs)

    steps = plan_skills(jobs, profile.skills, taxonomy, MAX_STEPS)
    print("%d jobs, %d ready today" % (len(jobs), ready(())))
    for size, step in enumerate(steps, start=1):
        best = max(combinations(candidates, size), key=ready)
        print("%d skill(s): greedy %d, best %d %s" % (size, step.total_ready, ready(best), best))


if __name__ == "__main__":
    main()
