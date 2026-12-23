"""Build the static website: collected postings in, a folder ready to publish out.

    meftah fetch
    python web/build.py --serve
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from meftah.analysis import analyze_jobs
from meftah.cli import JOBS_FILE, MIN_REQUIREMENTS
from meftah.planner import DEFAULT_THRESHOLD
from meftah.sources import load_jobs
from meftah.taxonomy import Taxonomy, load_taxonomy

WEB_FOLDER = Path(__file__).parent
PREVIEW_PORT = 8123
PAGES = ("index.html", "style.css", "app.mjs", "core.mjs")


def vocabulary(taxonomy: Taxonomy) -> Dict[str, Any]:
    """Export the skill patterns, so the website reads a CV exactly as Python does."""
    return {
        "implies": {name: sorted(skills) for name, skills in sorted(taxonomy.implies.items())},
        "aliases": dict(taxonomy._by_alias),
        "aliasPattern": taxonomy._alias_pattern.pattern,
        "caseSkills": list(taxonomy._case_skills),
        "casePattern": taxonomy._case_pattern.pattern,
    }


def job_records(source: Path, taxonomy: Taxonomy) -> List[Dict[str, Any]]:
    """Analyze postings and keep only the facts the page shows, never their full text."""
    return [
        {
            "company": job.company,
            "title": job.title,
            "locations": list(job.locations),
            "url": job.url,
            "required": [sorted(group) for group in job.required],
            "level": job.level,
            "degree": job.min_degree,
            "years": job.min_years,
            "conditions": list(job.conditions),
        }
        for job in analyze_jobs(load_jobs(source), taxonomy)
        if len(job.required) >= MIN_REQUIREMENTS
    ]


def build_site(source: Path, output: Path) -> int:
    """Write the site to `output` and return the number of jobs in it."""
    taxonomy = load_taxonomy()
    jobs = job_records(source, taxonomy)
    data = {
        "collectedOn": date.fromtimestamp(source.stat().st_mtime).isoformat(),
        "threshold": DEFAULT_THRESHOLD,
        "vocabulary": vocabulary(taxonomy),
        "jobs": jobs,
    }
    (output / "vendor").mkdir(parents=True, exist_ok=True)
    for name in PAGES:
        shutil.copy(str(WEB_FOLDER / name), str(output / name))
    for path in (WEB_FOLDER / "vendor").iterdir():
        shutil.copy(str(path), str(output / "vendor" / path.name))
    # A module instead of a fetched file: the page then needs no network permission at all.
    text = "export default %s;\n" % json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (output / "data.mjs").write_bytes(text.encode("utf-8", "replace"))
    return len(jobs)


class _Handler(SimpleHTTPRequestHandler):
    # Windows often maps scripts to text/plain, which browsers refuse to run.
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript"}


def serve(folder: Path) -> None:
    """Preview the site on this computer only, until interrupted."""
    print("Open http://localhost:%d (Ctrl+C to stop)" % PREVIEW_PORT, flush=True)
    handler = partial(_Handler, directory=str(folder))
    ThreadingHTTPServer(("127.0.0.1", PREVIEW_PORT), handler).serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Meftah website.")
    parser.add_argument("--jobs", type=Path, default=JOBS_FILE)
    parser.add_argument("--output", type=Path, default=Path("_site"))
    parser.add_argument("--serve", action="store_true", help="preview the result in a browser")
    args = parser.parse_args()
    print("Built %s with %d jobs" % (args.output, build_site(args.jobs, args.output)))
    if args.serve:
        serve(args.output)


if __name__ == "__main__":
    main()
