"""End-to-end tests: real files in, terminal output and HTML report out."""

import json
import re

import pytest

from meftah import cli, sources
from meftah.analysis import analyze_jobs, is_eligible, title_may_fit
from meftah.conditions import WORK_PERMIT
from meftah.models import Job
from meftah.taxonomy import load_taxonomy


def posting(title, body, location="Cairo", company="acme"):
    return Job(company, title, location, "https://example.com/" + title.replace(" ", "-"), body)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    jobs = [
        posting("Data Intern", "Requirements\n- Python\n- SQL"),
        posting("ML Intern", "Requirements\n- Python\n- SQL\n- Docker"),
        posting("Senior Data Scientist", "Requirements\n- Python\n- Spark"),
        posting("Research Intern (PhD)", "Requirements\n- Python\n- JAX"),
    ]
    sources.save_jobs(jobs, tmp_path / "data" / "jobs.json")
    (tmp_path / "profile.json").write_text(
        json.dumps({"skills": ["Python"], "degree": "bachelor", "levels": ["intern", "junior"]}),
        encoding="utf-8",
    )
    return tmp_path


def test_analyze_merges_same_opening_in_several_cities():
    jobs = [
        posting("Data Intern", "Requirements\n- SQL", location="Cairo"),
        posting("Data Intern", "Requirements\n- SQL", location="Dubai"),
    ]

    (merged,) = analyze_jobs(jobs, load_taxonomy())

    assert merged.locations == ("Cairo", "Dubai")


def test_eligibility_excludes_wrong_level_and_degree():
    jobs = analyze_jobs(
        [
            posting("Data Intern", "Requirements\n- SQL"),
            posting("Senior Analyst", "Requirements\n- SQL"),
            posting("Data Intern, PhD", "Requirements\n- SQL"),
        ],
        load_taxonomy(),
    )

    assert [is_eligible(j, "bachelor", {"intern"}, 0) for j in jobs] == [True, False, False]


def test_eligibility_excludes_jobs_asking_for_more_experience():
    (job,) = analyze_jobs(
        [posting("Junior Analyst", "Requirements\n- 2+ years of experience with SQL")], load_taxonomy()
    )

    assert [is_eligible(job, "bachelor", {"junior"}, years) for years in (0, 1, 2)] == [False, False, True]


def test_merged_opening_keeps_the_conditions_of_every_city():
    jobs = [
        posting("Data Intern", "Requirements\n- SQL", location="Cairo"),
        posting("Data Intern", "Requirements\n- SQL\n- Must have the right to work in the UK", location="London"),
    ]

    (merged,) = analyze_jobs(jobs, load_taxonomy())

    assert merged.conditions == (WORK_PERMIT,)


def test_report_uses_experience_from_the_profile(workspace, capsys):
    sources.save_jobs(
        [posting("Junior Analyst", "Requirements\n- Python\n- 2+ years of experience with SQL")],
        workspace / "data" / "jobs.json",
    )
    assert cli.main(["report"]) == 1
    assert "experience" in capsys.readouterr().err

    (workspace / "profile.json").write_text('{"skills": ["Python"], "experience": 2}', encoding="utf-8")

    assert cli.main(["report"]) == 0
    assert '"years": 2' in (workspace / "report.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("value", ['"two"', "-1", "true", "1.5"])
def test_report_rejects_bad_experience(workspace, capsys, value):
    (workspace / "profile.json").write_text('{"skills": ["Python"], "experience": %s}' % value, encoding="utf-8")

    assert cli.main(["report"]) == 1
    assert "not a valid profile" in capsys.readouterr().err


def test_report_prints_plan_and_writes_html(workspace, capsys):
    assert cli.main(["report", "--threshold", "1"]) == 0

    out = capsys.readouterr().out
    assert "SQL" in out
    html = (workspace / "report.html").read_text(encoding="utf-8")
    payload = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert [s["skill"] for s in payload["steps"]] == ["SQL", "Docker"]
    assert [j["title"] for j in payload["jobs"]] == ["Data Intern", "ML Intern"]


def test_report_includes_pasted_jobs(workspace, capsys):
    (workspace / "pasted").mkdir()
    (workspace / "pasted" / "local.txt").write_text(
        "Junior Data Analyst\nRequirements\n- Python\n- Tableau", encoding="utf-8"
    )

    cli.main(["report", "--threshold", "1"])

    assert "Junior Data Analyst" in (workspace / "report.html").read_text(encoding="utf-8")


def test_report_escapes_hostile_posting(workspace):
    sources.save_jobs(
        [posting("Data Intern </script><img src=x>", "Requirements\n- SQL\n- Python")],
        workspace / "data" / "jobs.json",
    )

    cli.main(["report"])

    assert "</script><img" not in (workspace / "report.html").read_text(encoding="utf-8")


def test_report_location_filter(workspace, capsys):
    assert cli.main(["report", "--location", "Berlin"]) == 1
    assert "No matching jobs" in capsys.readouterr().err


def test_report_without_profile_explains_next_step(workspace, capsys):
    (workspace / "profile.json").unlink()

    assert cli.main(["report"]) == 1
    assert "meftah profile" in capsys.readouterr().err


def test_report_rejects_unknown_skill_in_profile(workspace, capsys):
    (workspace / "profile.json").write_text('{"skills": ["Pyhton"]}', encoding="utf-8")

    assert cli.main(["report"]) == 1
    assert "Pyhton" in capsys.readouterr().err


def test_profile_reads_skills_from_text_cv(workspace, capsys):
    (workspace / "cv.txt").write_text("Skills: Python, Pandas, NLP", encoding="utf-8")

    assert cli.main(["profile", "cv.txt", "--force"]) == 0

    saved = json.loads((workspace / "profile.json").read_text(encoding="utf-8"))
    assert saved["skills"] == ["NLP", "Pandas", "Python"]
    assert saved["experience"] == 0


def test_profile_does_not_overwrite_without_force(workspace, capsys):
    (workspace / "cv.txt").write_text("Python", encoding="utf-8")

    assert cli.main(["profile", "cv.txt"]) == 1
    assert "--force" in capsys.readouterr().err


def test_fetch_saves_jobs_and_reports_failures(workspace, monkeypatch, capsys):
    result = sources.FetchResult((posting("Data Intern", "SQL"),), {"lever/x": "HTTP 404"})
    monkeypatch.setattr(sources, "fetch_all", lambda *a, **k: result)

    assert cli.main(["fetch"]) == 0

    out = capsys.readouterr()
    assert "1" in out.out
    assert "lever/x" in out.err
    assert len(sources.load_jobs(workspace / "data" / "jobs.json")) == 1


def test_fetch_keeps_old_data_when_everything_fails(workspace, monkeypatch, capsys):
    monkeypatch.setattr(
        sources, "fetch_all", lambda *a, **k: sources.FetchResult((), {"lever/x": "down"})
    )

    assert cli.main(["fetch"]) == 1
    assert len(sources.load_jobs(workspace / "data" / "jobs.json")) == 4


def test_title_may_fit_only_rejects_when_the_title_is_conclusive():
    levels = {"intern", "junior"}

    assert title_may_fit("Data Intern", levels)
    assert title_may_fit("Data Analyst", levels)
    assert not title_may_fit("Senior Data Analyst", levels)


@pytest.mark.parametrize("value", ["0", "1.5", "abc"])
def test_report_rejects_bad_threshold(workspace, value):
    with pytest.raises(SystemExit):
        cli.main(["report", "--threshold", value])


def test_report_rejects_bad_location_regex(workspace):
    with pytest.raises(SystemExit):
        cli.main(["report", "--location", "("])


def test_report_when_nothing_is_missing(workspace, capsys):
    (workspace / "profile.json").write_text('{"skills": ["Python", "SQL", "Docker"]}', encoding="utf-8")

    assert cli.main(["report"]) == 0
    assert "Nothing left to learn" in capsys.readouterr().out


def test_profile_reads_pdf(workspace):
    pypdf = pytest.importorskip("pypdf")
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(str(workspace / "blank.pdf"))

    # A page without text behaves like a scanned CV.
    assert cli.main(["profile", "blank.pdf", "--force"]) == 1


@pytest.mark.parametrize("name,content", [("cv.pdf", b"not a pdf"), ("cv.txt", b"\xff\xfe\xfa")])
def test_profile_unreadable_cv_is_a_clean_error(workspace, capsys, name, content):
    (workspace / name).write_bytes(content)

    assert cli.main(["profile", name, "--force"]) == 1
    assert "Error:" in capsys.readouterr().err


def test_profile_missing_cv(workspace, capsys):
    assert cli.main(["profile", "nope.pdf", "--force"]) == 1
    assert "not found" in capsys.readouterr().err


def test_corrupt_profile_is_a_clean_error(workspace, capsys):
    (workspace / "profile.json").write_text("[]", encoding="utf-8")

    assert cli.main(["report"]) == 1
    assert "not a valid profile" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "-1", "x"])
def test_report_rejects_non_positive_steps(workspace, value):
    with pytest.raises(SystemExit):
        cli.main(["report", "--steps", value])


def test_profile_with_wrong_type_is_a_clean_error(workspace, capsys):
    (workspace / "profile.json").write_text('{"skills": ["Python"], "degree": ["bachelor"]}', encoding="utf-8")

    assert cli.main(["report"]) == 1
    assert "not a valid profile" in capsys.readouterr().err


def test_report_mentions_jobs_without_a_stated_level(workspace, capsys):
    sources.save_jobs(
        [
            posting("Data Intern", "Requirements\n- Python\n- SQL"),
            posting("Data Analyst", "Requirements\n- Python\n- SQL"),
        ],
        workspace / "data" / "jobs.json",
    )

    cli.main(["report"])

    out = capsys.readouterr().out
    assert "1 more" in out
    assert "unspecified" in out
