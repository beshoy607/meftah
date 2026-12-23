"""Render results as terminal text and as a self-contained HTML page."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Sequence

from meftah.models import AnalyzedJob, Step
from meftah.planner import is_ready
from meftah.profile import Profile
from meftah.taxonomy import Taxonomy

TEMPLATE_FILE = Path(__file__).with_name("template.html")
PLACEHOLDER = "__MEFTAH_DATA__"


def build_payload(
    jobs: Sequence[AnalyzedJob],
    steps: Sequence[Step],
    profile: Profile,
    taxonomy: Taxonomy,
    threshold: float,
    collected_on: str,
) -> Dict[str, Any]:
    """Collect everything the page needs, so it works offline from one file."""
    known = taxonomy.expand(profile.skills)
    in_demand = {skill for job in jobs for group in job.required for skill in group}
    return {
        "collectedOn": collected_on,
        "threshold": threshold,
        "known": sorted(profile.skills),
        "readyNow": sum(1 for job in jobs if is_ready(job, known, threshold)),
        "steps": [
            {
                "skill": s.skill,
                "covers": list(s.covers),
                "unlocked": len(s.unlocked),
                "total": s.total_ready,
                "demand": s.demand,
            }
            for s in steps
        ],
        "implies": {
            skill: sorted(taxonomy.expand({skill}) - {skill})
            for skill in sorted(in_demand | profile.skills)
        },
        "jobs": [
            {
                "company": job.company,
                "title": job.title,
                "locations": list(job.locations),
                "url": job.url,
                "required": [sorted(group) for group in job.required],
                "years": job.min_years,
                "conditions": list(job.conditions),
            }
            for job in jobs
        ],
    }


def render_html(payload: Dict[str, Any]) -> str:
    """Embed the payload in the page.

    Postings are untrusted: escaping "<" keeps a title such as "</script>" from
    breaking out of the data block. The page itself only uses textContent.
    """
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE_FILE.read_text(encoding="utf-8").replace(PLACEHOLDER, data)


def render_text(payload: Dict[str, Any]) -> str:
    """Summarise the plan for the terminal."""
    lines = [
        "%d openings fit your level. Your skills match %d of them today."
        % (len(payload["jobs"]), payload["readyNow"]),
        "",
    ]
    if not payload["steps"]:
        return "\n".join(lines + ["Nothing left to learn for these jobs. Go apply!"])
    lines.append("Learn next:")
    for number, step in enumerate(payload["steps"], start=1):
        covers = " (covers %s)" % ", ".join(step["covers"]) if step["covers"] else ""
        lines.append(
            "  %d. %-28s +%-3d -> %d match%s"
            % (number, step["skill"], step["unlocked"], step["total"], covers)
        )
    return "\n".join(lines)
