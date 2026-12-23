"""The website repeats matching and planning in JavaScript. It must agree with Python."""

import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from meftah import sources
from meftah.conditions import WORK_PERMIT
from meftah.extract import skills_in_text
from meftah.models import AnalyzedJob, Job
from meftah.planner import plan_skills
from meftah.taxonomy import load_taxonomy

WEB = Path(__file__).parents[1] / "web"
sys.path.insert(0, str(WEB))

import build  # noqa: E402

TAXONOMY = load_taxonomy()
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

RUNNER = """
import { readFileSync } from "node:fs";
const core = await import(process.argv[1]);
const { vocabulary, texts, cases, eligible } = JSON.parse(readFileSync(0, "utf8"));
const skills = core.createVocabulary(vocabulary);
console.log(JSON.stringify({
  found: texts.map((t) => skills.find(t)),
  plans: cases.map((c) => core.planSkills(c.jobs, new Set(c.known), skills, c.threshold)),
  eligible: eligible && core.selectJobs(eligible.jobs, eligible.profile).map((j) => j.title),
}));
"""


def run_js(texts=(), cases=(), eligible=None):
    payload = {
        "vocabulary": build.vocabulary(TAXONOMY),
        "texts": list(texts),
        "cases": list(cases),
        "eligible": eligible,
    }
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", RUNNER, (WEB / "core.mjs").as_uri()],
        input=json.dumps(payload).encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8")
    return json.loads(result.stdout.decode("utf-8"))


CV_TEXTS = [
    "Skills: Python, R, SQL (PostgreSQL), C/C++, Go, scikit-learn, Scikit Learn",
    "Built a RAG chatbot with LangChain; fine-tuned transformers\nExcel | Power BI | T-SQL",
    "Java and JavaScript. Node.js, C#, .NET, CI/CD, A/B testing",
    "I excel at going to R&D meetings. Let's go to Spark Street",
    "Gensim, Sentence Transformers, NLP, natural-language processing",
    "GİT SCİKİT-LEARN ſql",
    "مهارات: Python و SQL",
    "",
]


@needs_node
def test_website_finds_the_same_skills_as_python():
    found = run_js(texts=CV_TEXTS)["found"]

    assert [set(f) for f in found] == [skills_in_text(t, TAXONOMY) for t in CV_TEXTS]


def random_case(seed):
    rng = random.Random(seed)
    pool = rng.sample(sorted(TAXONOMY.names), 25)
    jobs = [
        [sorted(rng.sample(pool, rng.randint(1, 3))) for _ in range(rng.randint(2, 7))]
        for _ in range(40)
    ]
    return {
        "jobs": [{"required": groups} for groups in jobs],
        "known": rng.sample(pool, 5),
        "threshold": rng.choice([0.5, 0.75, 1]),
    }


@needs_node
def test_website_recommends_the_same_plan_as_python():
    cases = [random_case(seed) for seed in range(60)]

    plans = run_js(cases=cases)["plans"]

    for case, plan in zip(cases, plans):
        jobs = [
            AnalyzedJob("", "", (), "", tuple(map(frozenset, j["required"])), frozenset(), "junior", None, None, ())
            for j in case["jobs"]
        ]
        expected = plan_skills(jobs, set(case["known"]), TAXONOMY, threshold=case["threshold"])
        assert plan == [
            {
                "skill": s.skill,
                "covers": list(s.covers),
                "unlocked": len(s.unlocked),
                "total": s.total_ready,
                "demand": s.demand,
            }
            for s in expected
        ]


@needs_node
def test_website_filters_by_level_degree_experience_and_location():
    fits = {"title": "fits", "level": "intern", "degree": None, "years": None, "locations": ["Cairo, Egypt"]}
    jobs = [
        fits,
        {**fits, "title": "no experience needed", "years": 0},
        {**fits, "title": "wrong level", "level": "senior"},
        {**fits, "title": "needs phd", "degree": "phd"},
        {**fits, "title": "needs experience", "years": 1},
        {**fits, "title": "elsewhere", "locations": ["Paris"]},
    ]
    profile = {"levels": ["intern"], "degree": "bachelor", "experience": 0, "location": " egypt, remote "}

    assert run_js(eligible={"jobs": jobs, "profile": profile})["eligible"] == ["fits", "no experience needed"]


def test_build_writes_a_complete_site(tmp_path):
    jobs = [
        Job("acme", "Data Intern </script>", "Cairo", "https://example.com/1", "Requirements\n- Python\n- 2+ years of experience with SQL\n- We cannot sponsor visas"),
        Job("acme", "One Skill Intern", "Cairo", "https://example.com/2", "Requirements\n- Python"),
    ]
    source = tmp_path / "jobs.json"
    sources.save_jobs(jobs, source)

    build.build_site(source, tmp_path / "site")

    text = (tmp_path / "site" / "data.mjs").read_text(encoding="utf-8")
    data = json.loads(text[len("export default ") : -2])
    assert [j["title"] for j in data["jobs"]] == ["Data Intern </script>"]
    assert data["jobs"][0]["required"] == [["Python"], ["SQL"]]
    assert data["jobs"][0]["years"] == 2
    assert data["jobs"][0]["conditions"] == [WORK_PERMIT]
    for name in ("index.html", "style.css", "app.mjs", "core.mjs", "vendor/pdf.min.mjs", "vendor/LICENSE"):
        assert (tmp_path / "site" / name).is_file(), name


def test_page_cannot_send_data_anywhere():
    html = (WEB / "index.html").read_text(encoding="utf-8")

    assert "default-src 'none'" in html
    assert "connect-src 'none'" in html
    assert "form-action 'none'" in html
    assert "unsafe" not in html
