import pytest

from meftah.level import infer_level, min_degree, min_years


@pytest.mark.parametrize(
    "title,years,expected",
    [
        ("Machine Learning Intern", None, "intern"),
        ("Working Student Data Analytics", None, "intern"),
        ("Internal Tools Data Engineer", None, "unspecified"),
        ("Junior Data Analyst", None, "junior"),
        ("Data Scientist, New Grad", None, "junior"),
        ("Associate Data Scientist", None, "junior"),
        ("Associate Manager, Analytics", None, "senior"),
        ("Senior Data Scientist", 1, "senior"),
        ("Staff ML Engineer", None, "senior"),
        ("Data Analyst", 2, "junior"),
        ("Data Analyst", 0, "junior"),
        ("Data Analyst", 3, "mid"),
        ("Data Analyst", 5, "senior"),
        ("Data Analyst", None, "unspecified"),
        ("Member of Technical Staff - New Grad", None, "junior"),
        ("Member of Technical Staff, ML", None, "unspecified"),
        ("Junior Data Analyst, Lead Generation", None, "junior"),
    ],
)
def test_infer_level(title, years, expected):
    assert infer_level(title, years) == expected


@pytest.mark.parametrize(
    "lines,expected",
    [
        (["3+ years of experience in Python"], 3),
        (["2-4 years of experience"], 2),
        (["2 to 4 years experience"], 2),
        (["5+ years of experience, or 3+ years with a Master's"], 3),
        (["2+ years of SQL experience", "5+ years of industry experience"], 5),
        (["We were founded 12 years ago"], None),
        (["1.5 years of experience"], 1),
        (["0.5-2 years of experience"], 0),
        (["4+ years of total experience, including 2+ years working on training platforms"], 4),
        (["3+ years of engineering or technical experience, with at least 1 year working with LLMs"], 3),
        (["4+ years of experience and a Bachelor's or 2+ years and a Master's"], 2),
        (["Extensive internship experience or 1-2 years of full-time work experience"], 0),
        (["1+ years of professional experience, or a track record of strong internships"], 0),
        (["1-3 years in data science or a related role (post-graduate internships count)"], 1),
        (["Fresh graduate or < 1 year of relevant experience"], 0),
        (["Candidates should have less than 2 years of relevant work experience"], 0),
        (["Building on more than 30 years of investing experience"], None),
        (["At least 2 years of university education, or equivalent work experience"], None),
        (["At least 18 years old and eligible to work in the US"], None),
        ([], None),
    ],
)
def test_min_years(lines, expected):
    assert min_years(lines) == expected


@pytest.mark.parametrize(
    "title,lines,expected",
    [
        ("Data Science Intern (PhD)", ["Bachelor's degree"], "phd"),
        ("Summer Intern, BS/MS/PhD, Data", [], "bachelor"),
        ("ML Intern, MS/PhD", [], "master"),
        ("Data Intern", ["Pursuing a Bachelor's or Master's degree"], "bachelor"),
        ("Data Intern", ["Currently enrolled in a PhD program"], "phd"),
        ("Data Intern", ["Advanced MS Excel and MS Office"], None),
        ("Data Intern", ["Student of computer science"], None),
        ("Data Intern", ["Latency below 100 ms", "MS Azure and MS Access"], None),
    ],
)
def test_min_degree(title, lines, expected):
    assert min_degree(title, lines) == expected
