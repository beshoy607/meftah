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
