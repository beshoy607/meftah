"""Command line: profile -> fetch -> report."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

from meftah import __version__, sources
from meftah.analysis import analyze_jobs, is_eligible, title_may_fit
from meftah.models import AnalyzedJob
from meftah.planner import DEFAULT_STEPS, DEFAULT_THRESHOLD, plan_skills
from meftah.profile import Profile, load_profile, profile_from_cv, save_profile
from meftah.report import build_payload, render_html, render_text
from meftah.taxonomy import load_taxonomy

PROFILE_FILE = Path("profile.json")
JOBS_FILE = Path("data") / "jobs.json"
PASTED_FOLDER = Path("pasted")

# One recognised skill says too little to call someone ready for the job.
MIN_REQUIREMENTS = 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run a command and return the process exit code."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # Windows consoles may not support every character
            stream.reconfigure(errors="replace")
    args = _parser().parse_args(argv)
    try:
        return args.run(args)
    except (sources.DataError, OSError) as error:
        print("Error: %s" % error, file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meftah", description="Find the skill that unlocks the most jobs for you."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    profile = commands.add_parser("profile", help="detect your skills from a CV (.pdf or .txt)")
    profile.add_argument("cv", type=Path)
    profile.add_argument("--force", action="store_true", help="replace an existing profile.json")
    profile.set_defaults(run=_profile)

    fetch = commands.add_parser("fetch", help="collect current postings from public job boards")
    fetch.add_argument("--titles", default=sources.DATA_AI_TITLES, type=_pattern, help="regex a job title must match")
    fetch.set_defaults(run=_fetch)

    report = commands.add_parser("report", help="rank skills and write report.html")
    report.add_argument("--threshold", type=_share, default=DEFAULT_THRESHOLD, help="share of requirements that counts as ready (default: %(default)s)")
    report.add_argument("--steps", type=_positive_int, default=DEFAULT_STEPS, help="skills to recommend (default: %(default)s)")
    report.add_argument("--location", type=_pattern, help="regex a location must match, e.g. 'remote|egypt'")
    report.add_argument("--output", type=Path, default=Path("report.html"))
    report.set_defaults(run=_report)
    return parser


def _share(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = 0.0
    if not 0 < value <= 1:
        raise argparse.ArgumentTypeError("must be a number above 0 and up to 1")
    return value


def _positive_int(text: str) -> int:
    if not text.isdecimal() or int(text) == 0:
        raise argparse.ArgumentTypeError("must be a whole number above 0")
    return int(text)


def _pattern(text: str) -> str:
    try:
        re.compile(text)
    except re.error as error:
        raise argparse.ArgumentTypeError("invalid regular expression: %s" % error) from None
    return text


def _profile(args: argparse.Namespace) -> int:
    if PROFILE_FILE.exists() and not args.force:
        raise sources.DataError("%s already exists. Use --force to replace it." % PROFILE_FILE)
    profile = profile_from_cv(args.cv, load_taxonomy())
    save_profile(profile, PROFILE_FILE)
    print("Found %d skills: %s" % (len(profile.skills), ", ".join(sorted(profile.skills))))
    print("Saved to %s. Open it and correct anything that is wrong." % PROFILE_FILE)
    return 0


def _fetch(args: argparse.Namespace) -> int:
    result = sources.fetch_all(sources.load_companies(), title_pattern=args.titles)
    for board, reason in result.errors.items():
        print("Skipped %s: %s" % (board, reason), file=sys.stderr)
    if not result.jobs:
        raise sources.DataError("No postings collected, so existing data was kept.")
    sources.save_jobs(result.jobs, JOBS_FILE)
    print("Saved %d postings to %s" % (len(result.jobs), JOBS_FILE))
    return 0


def _report(args: argparse.Namespace) -> int:
    taxonomy = load_taxonomy()
    profile = load_profile(PROFILE_FILE, taxonomy)
    postings = sources.load_jobs(JOBS_FILE) + sources.load_pasted(PASTED_FOLDER)
    postings = [job for job in postings if title_may_fit(job.title, profile.levels)]
    analyzed = analyze_jobs(postings, taxonomy)
    jobs = _select(analyzed, profile, args.location)
    if not jobs:
        raise sources.DataError("No matching jobs. Try another --location, or change levels or experience in profile.json.")

    steps = plan_skills(jobs, profile.skills, taxonomy, args.steps, args.threshold)
    collected_on = date.fromtimestamp(JOBS_FILE.stat().st_mtime).isoformat()
    payload = build_payload(jobs, steps, profile, taxonomy, args.threshold, collected_on)
    args.output.write_bytes(render_html(payload).encode("utf-8", "replace"))
    print(render_text(payload))
    if "unspecified" not in profile.levels:
        unclear = _select(analyzed, replace(profile, levels=frozenset({"unspecified"})), args.location)
        if unclear:
            print(
                '\n%d more do not state a level. Add "unspecified" to levels in %s to include them.'
                % (len(unclear), PROFILE_FILE)
            )
    print("\nFull report: %s" % args.output)
    return 0


def _select(
    jobs: Sequence[AnalyzedJob], profile: Profile, location: Optional[str]
) -> List[AnalyzedJob]:
    """Keep jobs that fit the person and list enough skills to judge."""
    where = re.compile(location, re.I) if location else None
    return [
        job
        for job in jobs
        if len(job.required) >= MIN_REQUIREMENTS
        and is_eligible(job, profile.degree, profile.levels, profile.experience)
        and (where is None or any(where.search(place) for place in job.locations))
    ]


if __name__ == "__main__":
    sys.exit(main())
