"""Sentences below are shortened from real postings."""

import pytest

from meftah.conditions import CITIZENS, CLEARANCE, SCHOOL, WORK_PERMIT, find_conditions


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Applicants must have the legal right to work in the UK.", (WORK_PERMIT,)),
        ("Unfortunately, we are unable to provide visa sponsorship for this role.", (WORK_PERMIT,)),
        ("Visa sponsorship is not offered for this role.", (WORK_PERMIT,)),
        ("This position is not eligible for immigration sponsorship.", (WORK_PERMIT,)),
        ("Work authorization: We do not sponsor visas for Fellows.", (WORK_PERMIT,)),
        ("Applicants must be currently legally authorized to work in the United States.", (WORK_PERMIT,)),
        ("- Authorization to work in the United States is required.", (WORK_PERMIT,)),
        ("- You'll need existing work authorisation in the United States.", (WORK_PERMIT,)),
        ("Must be legally eligible to work in Canada without requiring company sponsorship.", (WORK_PERMIT,)),
        ("Pursuing a Bachelor's degree from a university in Canada (required).", (SCHOOL,)),
        ("You’re currently enrolled at a Serbian university: Bachelor’s or Master’s.", (SCHOOL,)),
        ("We accept students eligible for CPT/OPT.", (SCHOOL,)),
        ("This role will require an active TS security clearance.", (CLEARANCE,)),
        ("- At least an active Secret clearance.", (CLEARANCE,)),
        ("U.S. Citizenship is required for this position.", (CITIZENS,)),
        ("(*citizens/permanent residents only)", (CITIZENS,)),
        ("Priority will be given to qualified Saudi nationals.", (CITIZENS,)),
    ],
)
def test_finds_conditions_that_skills_cannot_meet(text, expected):
    assert find_conditions("Data Intern", text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Visa sponsorship: We do sponsor visas!",
        "However, we aren't able to successfully sponsor visas for every role and every candidate.",
        "We do sponsor and take over sponsorship of employment visas for this role.",
        "We hire without regard to race, national origin, citizenship or protected veteran status.",
        "The Company may not be able to employ candidates who have certain U.S. visa categories.",
        "All offers are contingent upon the legal right to work at the company.",
        "We are unable to obtain sponsorship for candidates who currently have citizenship from Russia.",
        "You must be able to work under U.S. export laws without sponsorship for an export license.",
        "While a security clearance is not required, it is a strong plus.",
        "Act as an executive sponsor for strategic customers.",
        "Pursuing a degree at an accredited university in a technical field.",
        "Reduce the clearance cycle time of our safety cases.",
        "Creating applications that will impact millions of citizens.",
        "INTERNATIONAL STUDENTS are encouraged to apply.",
        "",
    ],
)
def test_ignores_text_that_sets_no_condition(text):
    assert find_conditions("Data Intern", text) == ()


def test_reads_the_title_and_lists_each_condition_once():
    text = "<p>Must have the right to work in the UK.</p><p>We cannot sponsor visas.</p>"

    assert find_conditions("Associate Data Scientist - (Emirati National)", text) == (WORK_PERMIT, CITIZENS)


def test_long_untrusted_text_is_read_quickly():
    import time

    start = time.perf_counter()
    find_conditions("Data Intern", "authorized to work " * 20_000 + "a" * 50_000)

    assert time.perf_counter() - start < 2
