"""Spot conditions that no skill can meet, such as a work permit or a national school.

They are shown as warnings and never hide a job: whether one applies depends on
the reader's nationality and school, which Meftah does not ask for.
"""

from __future__ import annotations

import re
from typing import Tuple

from meftah.extract import html_to_text

WORK_PERMIT = "you may need permission to work there already"
CITIZENS = "open only to certain citizens, or prefers them"
SCHOOL = "for students of schools in a certain country"
CLEARANCE = "mentions a security clearance"

_SENTENCE_END = re.compile(r"(?<=[.;!?])\s+|\n")
# Equal-opportunity statements, and rules that only concern some candidates or some roles.
_NOT_A_CONDITION = re.compile(
    r"without regard|regardless|discriminat|protected|equal opportunit|\brace\b|"
    r"export licen[sc]e|not required|every role|contingent|\bmay not be able\b|citizenship from|^\W*if\b",
    re.I,
)
_PATTERNS = (
    (
        WORK_PERMIT,
        re.compile(
            r"(?:unable|not able|not currently able|cannot|can[’']t|do not|don[’']t) (?:to )?"
            r"(?:\w+ ){0,4}?(?:visas?\b|sponsor)|"
            r"sponsorship (?:or support )?(?:is|are) (?:not|un)|"
            r"not eligible for (?:\w+ )?sponsorship|without (?:\w+ ){0,2}sponsorship|"
            r"(?:must|need|required?|applicants|candidates)\b.{0,60}?"
            r"(?:(?:authori[sz]ed|eligible) to work|right to work|work authori[sz]ation)|"
            r"(?:existing|current|independently) (?:right to work|work authori[sz]ation|authori[sz]ed to work)|"
            r"(?:authori[sz]ation|right) to work .{0,60}?\brequired",
            re.I,
        ),
    ),
    (
        CITIZENS,
        re.compile(
            r"citizenship (?:is )?required|citizenship and eligib|must be an? .{0,20}?\bcitizen\b|"
            r"citizens?\s?(?:/|or) ?permanent residents? only|"
            r"(?:priority|preference) .{0,40}?\bnationals\b|\(\w+ nationals?\)",
            re.I,
        ),
    ),
    (
        SCHOOL,
        # Case matters: "a university in Canada" is a condition, "in a technical field" is not.
        re.compile(
            r"\buniversity in (?:the )?[A-Z]|\b[Ee]nrolled (?:at|in) an? [A-Z]\w+ (?:university|school)|\bCPT\b"
        ),
    ),
    (CLEARANCE, re.compile(r"\b(?:security|secret|TS|TS/SCI) clearance\b", re.I)),
)


def find_conditions(title: str, description: str) -> Tuple[str, ...]:
    """Return a short warning for each kind of condition the posting sets."""
    sentences = [title] + [
        sentence
        for sentence in _SENTENCE_END.split(html_to_text(description))
        if not _NOT_A_CONDITION.search(sentence)
    ]
    return tuple(label for label, pattern in _PATTERNS if any(map(pattern.search, sentences)))
