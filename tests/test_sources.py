import gzip
import http.client
import io
import urllib.error
import zlib

import pytest

from meftah import sources
from meftah.models import Job

GREENHOUSE = {
    "jobs": [
        {
            "title": "Data Intern",
            "location": {"name": "Cairo"},
            "content": "&lt;p&gt;SQL&lt;/p&gt;",
            "absolute_url": "https://gh.example/1",
        }
    ]
}
LEVER = [
    {
        "text": "ML Engineer",
        "categories": {"location": "Remote"},
        "description": "<p>Hello</p>",
        "lists": [{"text": "Requirements", "content": "<li>Python</li>"}],
        "hostedUrl": "https://lever.example/1",
    }
]
ASHBY = {
    "jobs": [
        {
            "title": "Data Analyst",
            "location": "Berlin",
            "descriptionHtml": "<p>Tableau</p>",
            "jobUrl": "https://ashby.example/1",
        }
    ]
}


def test_parse_greenhouse_unescapes_description():
    assert sources.parse("greenhouse", "acme", GREENHOUSE) == [
        Job("acme", "Data Intern", "Cairo", "https://gh.example/1", "<p>SQL</p>")
    ]


def test_parse_lever_keeps_section_headings():
    (job,) = sources.parse("lever", "acme", LEVER)

    assert "<h3>Requirements</h3>" in job.description
    assert job.location == "Remote"


def test_parse_ashby():
    (job,) = sources.parse("ashby", "acme", ASHBY)

    assert (job.title, job.description) == ("Data Analyst", "<p>Tableau</p>")


def test_parse_skips_records_with_missing_fields():
    assert sources.parse("greenhouse", "acme", {"jobs": [{"title": "No url"}]}) == []


def test_parse_rejects_non_http_links():
    bad = {"jobs": [dict(GREENHOUSE["jobs"][0], absolute_url="javascript:alert(1)")]}

    assert sources.parse("greenhouse", "acme", bad) == []


def test_fetch_all_reports_failures_without_losing_other_boards():
    def fake_get(url):
        if "broken" in url:
            raise urllib.error.URLError("down")
        return GREENHOUSE

    result = sources.fetch_all({"greenhouse": ["acme", "broken"]}, get_json=fake_get)

    assert [j.company for j in result.jobs] == ["acme"]
    assert list(result.errors) == ["greenhouse/broken"]


def test_fetch_all_filters_titles():
    result = sources.fetch_all(
        {"greenhouse": ["acme"]}, title_pattern="engineer", get_json=lambda url: GREENHOUSE
    )

    assert result.jobs == ()


@pytest.mark.parametrize(
    "title,is_wanted",
    [
        ("Data Scientist", True),
        ("Data Scientist (Sales)", True),
        ("Sales Analytics Intern 2027", True),
        ("Staff Data Scientist, Product Marketing", True),
        ("Data & AI Consultant", True),
        ("Account Executive, AI Native (NYC)", False),
        ("AI Sales Director", False),
        ("Director, Growth Sales (AI & Digital Natives)", False),
        ("Associate (AI) Solution Consultant", False),
        ("Associate Applied (AI) Value Engineer - Orbit Program", False),
        ("Recruiter, AI Research", False),
        ("Senior Counsel, AI Product", False),
        ("Senior Product Marketing Manager - AI Security", False),
        ("Digital Customer Success Manager, AI & Automation", False),
        ("Staff Product Designer, AI", False),
        ("Backend Engineer", False),
    ],
)
def test_default_titles_leave_out_sales_and_similar_roles(title, is_wanted):
    payload = {"jobs": [{"title": title, "absolute_url": "https://gh.example/1"}]}

    result = sources.fetch_all({"greenhouse": ["acme"]}, get_json=lambda url: payload)

    assert bool(result.jobs) == is_wanted


class FakeResponse(io.BytesIO):
    headers = {"Content-Encoding": "gzip"}


def fake_response(body):
    """Mimic urlopen's result: a gzip-compressed stream usable in a with block."""
    response = FakeResponse(gzip.compress(body))
    return response


def test_get_json_decodes_gzip(monkeypatch):
    monkeypatch.setattr(sources.urllib.request, "urlopen", lambda *a, **k: fake_response(b'{"ok": 1}'))

    assert sources.get_json("https://example.com") == {"ok": 1}


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "data" / "jobs.json"
    jobs = [Job("acme", "محلل بيانات", "القاهرة", "https://e.com", "SQL")]

    sources.save_jobs(jobs, path)

    assert sources.load_jobs(path) == jobs


def test_load_jobs_missing_file_explains_next_step(tmp_path):
    with pytest.raises(sources.DataError, match="meftah fetch"):
        sources.load_jobs(tmp_path / "nope.json")


def test_load_jobs_corrupt_file(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(sources.DataError, match="not valid"):
        sources.load_jobs(path)


def test_load_pasted_uses_first_line_as_title(tmp_path):
    (tmp_path / "wuzzuf.txt").write_text("Data Analyst Intern\nRequirements\n- SQL", encoding="utf-8")

    (job,) = sources.load_pasted(tmp_path)

    assert job.title == "Data Analyst Intern"
    assert job.company == "wuzzuf"
    assert "SQL" in job.description


def test_load_pasted_missing_folder_is_empty(tmp_path):
    assert sources.load_pasted(tmp_path / "none") == []


def test_bundled_company_list_is_well_formed():
    companies = sources.load_companies()

    assert set(companies) == {"greenhouse", "lever", "ashby"}
    assert all(boards and len(set(boards)) == len(boards) for boards in companies.values())


@pytest.mark.parametrize(
    "failure",
    [http.client.IncompleteRead(b""), http.client.BadStatusLine("x"), zlib.error("bad"), RecursionError()],
)
def test_fetch_all_survives_any_broken_response(failure):
    def fake_get(url):
        if "broken" in url:
            raise failure
        return GREENHOUSE

    result = sources.fetch_all({"greenhouse": ["broken", "acme"]}, get_json=fake_get)

    assert len(result.jobs) == 1
    assert list(result.errors) == ["greenhouse/broken"]


@pytest.mark.parametrize("payload", [{"jobs": None}, {"jobs": [{"title": 1, "content": 1}]}, []])
def test_fetch_all_survives_unexpected_payloads(payload):
    assert sources.fetch_all({"greenhouse": ["acme"]}, get_json=lambda url: payload).jobs == ()


def test_get_json_refuses_oversized_response(monkeypatch):
    monkeypatch.setattr(sources, "MAX_RESPONSE_BYTES", 1000)
    monkeypatch.setattr(
        sources.urllib.request, "urlopen", lambda *a, **k: fake_response(b'"' + b"a" * 100_000 + b'"')
    )

    with pytest.raises(ValueError, match="too large"):
        sources.get_json("https://example.com")


def test_save_jobs_replaces_invalid_unicode(tmp_path):
    path = tmp_path / "jobs.json"

    sources.save_jobs([Job("acme", "Data \ud800 Intern", "", "https://e.com", "")], path)

    assert sources.load_jobs(path)[0].title == "Data ? Intern"


def test_load_pasted_wrong_encoding_names_the_file(tmp_path):
    (tmp_path / "job.txt").write_bytes("Analyst\nWe’re hiring".encode("cp1252"))

    with pytest.raises(sources.DataError, match="job.txt"):
        sources.load_pasted(tmp_path)
