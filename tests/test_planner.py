from meftah.models import AnalyzedJob
from meftah.planner import coverage, is_ready, plan_skills
from meftah.taxonomy import load_taxonomy

TAXONOMY = load_taxonomy()


def job(*groups, title="Data Intern"):
    return AnalyzedJob(
        company="acme",
        title=title,
        locations=("Cairo",),
        url="https://example.com",
        required=tuple(frozenset(g.split("|")) for g in groups),
        preferred=frozenset(),
        level="intern",
        min_years=None,
        min_degree=None,
    )


def test_coverage_counts_alternatives_as_satisfied():
    assert coverage(job("Python|R", "SQL"), {"Python"}) == 0.5


def test_job_without_requirements_is_never_ready():
    assert not is_ready(job(), {"Python"}, threshold=0.5)


def test_threshold_is_inclusive():
    posting = job("Python", "SQL", "Docker", "AWS")

    assert is_ready(posting, {"Python", "SQL", "Docker"}, threshold=0.75)


def test_plan_picks_skill_unlocking_most_jobs_first():
    jobs = [job("Python", "SQL"), job("Python", "SQL"), job("Python", "Docker")]

    steps = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=2, threshold=1.0)

    assert [s.skill for s in steps] == ["SQL", "Docker"]
    assert steps[0].unlocked == (0, 1)
    assert [s.total_ready for s in steps] == [2, 3]


def test_plan_does_not_count_already_ready_jobs_as_unlocked():
    jobs = [job("Python", "Python|R"), job("Python", "SQL")]

    steps = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=1, threshold=1.0)

    assert steps[0].unlocked == (1,)
    assert steps[0].total_ready == 2


def test_plan_gets_past_jobs_that_need_two_new_skills():
    jobs = [job("Python", "SQL", "Docker")]

    steps = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=2, threshold=1.0)

    assert {s.skill for s in steps} == {"SQL", "Docker"}
    assert steps[-1].total_ready == 1


def test_plan_uses_implied_skills():
    jobs = [job("Python", "Deep Learning", "PyTorch|TensorFlow")]

    steps = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=1, threshold=1.0)

    assert steps[0].skill in {"PyTorch", "TensorFlow"}
    assert steps[0].total_ready == 1


def test_plan_stops_when_nothing_is_missing():
    assert plan_skills([job("Python")], {"Python"}, TAXONOMY) == ()


def test_plan_handles_empty_market():
    assert plan_skills([], {"Python"}, TAXONOMY) == ()


def test_plan_does_not_modify_inputs():
    known = {"Python"}

    plan_skills([job("Python", "SQL")], known, TAXONOMY)

    assert known == {"Python"}


def test_plan_recommends_the_foundation_when_it_unlocks_nearly_as_much():
    jobs = [job("Python", "SQL"), job("Python", "SQL"), job("Python", "PostgreSQL")]

    steps = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=1, threshold=1.0)

    assert steps[0].skill == "SQL"


def test_plan_keeps_the_specific_skill_when_the_foundation_is_not_enough():
    jobs = [job("Python", "PyTorch"), job("Python", "PyTorch"), job("Python", "Deep Learning")]

    steps = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=1, threshold=1.0)

    assert steps[0].skill == "PyTorch"


def test_step_lists_what_the_skill_brings_along_and_counts_its_demand():
    jobs = [job("Python", "RAG"), job("Python", "LLMs & GenAI"), job("Python", "RAG")]

    (step,) = plan_skills(jobs, {"Python"}, TAXONOMY, max_steps=1, threshold=1.0)

    assert step.skill == "RAG"
    assert step.covers == ("LLMs & GenAI",)
    assert step.demand == 3
