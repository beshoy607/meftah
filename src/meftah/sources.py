"""Collect postings from public job-board APIs and from files the user pastes in."""

from __future__ import annotations

import gzip
import html
import json
import logging
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, NamedTuple, Sequence, Tuple

from meftah import __version__
from meftah.models import Job

logger = logging.getLogger(__name__)

COMPANIES_FILE = Path(__file__).with_name("companies.json")
TIMEOUT_SECONDS = 20
WORKERS = 16
MAX_RESPONSE_BYTES = 100 * 1024 * 1024

# These endpoints are published by each vendor for embedding job boards; no login is involved.
_ENDPOINTS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/%s/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/%s?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/%s",
}

# Companies put "AI" and "Data" in the titles of people who sell those products.
_NOT_TECHNICAL = (
    r"account (?:executive|director|manager)|sales (?:director|manager|specialist|engineer|leader|enablement|compensation)|"
    r"(?:growth|enterprise|customer|ai|product|commercial) sales\b|pre-?sales|business development|"
    r"recruiter|counsel|marketing manager|customer success manager|solutions? consultant|"
    r"value engineer|value partner|business partner|(?:product|brand) designer"
)
DATA_AI_TITLES = (
    r"^(?!.*\b(?:" + _NOT_TECHNICAL + r")).*"
    r"\b(?:data(?! ?(?:cent(?:er|re)|protection|privacy|entry))|analytics|machine learning|ml|ai|nlp|"
    r"deep learning|computer vision|applied scientist|research (?:engineer|scientist)|"
    r"business intelligence|bi (?:analyst|developer))\b"
)


class DataError(Exception):
    """A data file is missing or unusable; the message tells the user what to do."""


class FetchResult(NamedTuple):
    """Postings collected, plus boards that failed as {"vendor/board": reason}."""

    jobs: Tuple[Job, ...]
    errors: Mapping[str, str]


def load_companies(path: Path = COMPANIES_FILE) -> Dict[str, List[str]]:
    """Load the boards to query, grouped by vendor."""
    return json.loads(path.read_text(encoding="utf-8"))


def get_json(url: str) -> Any:
    """GET a JSON document, asking for compression because boards run to megabytes."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "meftah/%s" % __version__, "Accept-Encoding": "gzip"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        is_compressed = response.headers.get("Content-Encoding") == "gzip"
        stream = gzip.GzipFile(fileobj=response) if is_compressed else response
        body = stream.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("response too large")
    return json.loads(body.decode("utf-8"))


def parse(vendor: str, company: str, payload: Any) -> List[Job]:
    """Convert a vendor response to jobs, skipping records without a title or web link."""
    records = payload if vendor == "lever" else payload.get("jobs") or []
    jobs = (_to_job(vendor, company, record) for record in records)
    return [job for job in jobs if job.title and job.url.startswith(("https://", "http://"))]


def _to_job(vendor: str, company: str, record: Mapping[str, Any]) -> Job:
    if vendor == "greenhouse":
        title, url = record.get("title"), record.get("absolute_url")
        location = (record.get("location") or {}).get("name")
        description = html.unescape(record.get("content") or "")
    elif vendor == "lever":
        title, url = record.get("text"), record.get("hostedUrl")
        location = (record.get("categories") or {}).get("location")
        sections = "".join(
            "<h3>%s</h3><ul>%s</ul>" % (s.get("text", ""), s.get("content", ""))
            for s in record.get("lists") or []
        )
        description = (record.get("description") or "") + sections
    else:
        title, url = record.get("title"), record.get("jobUrl")
        location = record.get("location")
        description = record.get("descriptionHtml") or ""
    return Job(company, (title or "").strip(), (location or "").strip(), url or "", description)


def fetch_all(
    companies: Mapping[str, Sequence[str]],
    title_pattern: str = DATA_AI_TITLES,
    get_json: Callable[[str], Any] = get_json,
) -> FetchResult:
    """Query every board in parallel. One failing board never loses the others."""
    wanted = re.compile(title_pattern, re.I)
    boards = [(vendor, board) for vendor, names in companies.items() for board in names]

    def fetch(target: Tuple[str, str]) -> Tuple[List[Job], str]:
        vendor, board = target
        try:
            return parse(vendor, board, get_json(_ENDPOINTS[vendor] % board)), ""
        except urllib.error.HTTPError as error:
            return [], "HTTP %d" % error.code
        except Exception as error:  # noqa: BLE001 - whatever a vendor sends, keep the other boards
            logger.debug("%s/%s failed", vendor, board, exc_info=True)
            return [], str(error) or type(error).__name__

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(fetch, boards))

    return FetchResult(
        tuple(job for jobs, _ in results for job in jobs if wanted.search(job.title)),
        {"/".join(board): reason for board, (_, reason) in zip(boards, results) if reason},
    )


def save_jobs(jobs: Iterable[Job], path: Path) -> None:
    """Write jobs to a JSON file, creating the folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps([asdict(j) for j in jobs], ensure_ascii=False)
    # Encode before opening the file, so that bad characters can never leave it empty.
    path.write_bytes(text.encode("utf-8", "replace"))


def load_jobs(path: Path) -> List[Job]:
    """Read jobs saved by `save_jobs`."""
    try:
        return [Job(**record) for record in json.loads(path.read_text(encoding="utf-8"))]
    except FileNotFoundError:
        raise DataError("No jobs collected yet. Run: meftah fetch") from None
    except (ValueError, TypeError) as error:
        raise DataError("%s is not valid. Run: meftah fetch (%s)" % (path, error)) from error


def load_pasted(folder: Path) -> List[Job]:
    """Read .txt files holding postings copied by hand: first line is the title."""
    jobs = []
    for path in sorted(folder.glob("*.txt")):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise DataError("%s is not UTF-8. Save it again with UTF-8 encoding." % path) from None
        title, _, body = text.strip().partition("\n")
        if title:
            jobs.append(Job(path.stem, title.strip(), "", "", body))
    return jobs
