"""Turn a job description into required and preferred skills.

The hard part is not spotting skill names but reading the logic around them:
"Python or R" is one requirement, "Python and R" is two, and "Docker is a plus"
is none.
"""

from __future__ import annotations

import html
import re
from typing import FrozenSet, Iterable, List, NamedTuple, Sequence, Set, Tuple

from meftah.models import Requirement
from meftah.taxonomy import Mention, Taxonomy

MAX_HEADING_WORDS = 10
SUFFIX_WINDOW = 30
# Postings are untrusted. Real ones stay far below these limits, which bound the regex work.
MAX_DESCRIPTION_CHARS = 100_000
MAX_LINE_CHARS = 2_000

_OFF_TOPIC = re.compile(
    r"benefit|compensation|salary|perks|in-office|equal opportunit|pay range|what we offer|"
    r"we offer|privacy|accommodation",
    re.I,
)
_PREFERRED_HEADING = re.compile(
    r"prefer|nice[ -]to[ -]ha|bonus|stand out|candidate(?:s)? (?:may |might |will )?also|even better|"
    r"extra credit|not required|desirable|good to have|\bplus(?:es)?\b",
    re.I,
)
_REQUIRED_HEADING = re.compile(
    r"requirement|required|qualif|you have|you['’]?(?:ll| will)? (?:bring|need|have)|looking for|"
    r"about you|who you are|good fit|thrive|\bskills\b|must[ -]have|minimum|hear from you|"
    r"great candidate|your (?:profile|experience|background)|^experience$",
    re.I,
)
_OTHER_HEADING = re.compile(
    r"responsib|you['’]?(?:ll| will)|\bdo\b|about (?:us|the)|the role|the team|impact|mission|"
    r"how we|why |community|day[ -]to[ -]day|interview|process|location",
    re.I,
)
_PREFERRED_LINE = re.compile(
    r"\bpreferred\b|\ba plus\b|\ba bonus\b|\bbonus\b|nice[ -]to[ -]have|\bideally\b|"
    r"not required|\bdesirable\b|\ban advantage\b",
    re.I,
)

_STARTS_PREFERRED = re.compile(r"^\W*(?:preferred|nice[ -]to[ -]have|bonus|ideally|desirable)\b", re.I)
# Where a line can be cut so that "Docker is a plus" does not drag its neighbours along.
_SENTENCE_BREAK = re.compile(r"(?<!e\.g\.)(?<!i\.e\.)(?<=[.;])\s+", re.I)
_LAST_COMMA_ITEM = re.compile(r",\s+(?!(?:and|or)\b)(?=[^,]*$)", re.I)
# Sentences about the candidate that merely contain a heading word such as "mission".
_NOT_A_HEADING = re.compile(
    r"^(?:passion|ability|strong|solid|excellent|proven|experience (?:with|in))\b", re.I
)

# Text allowed between two skills of the same list, e.g. ", " or " and/or ".
_LIST_GAP = re.compile(r"^[\s,/&•-]*(?:(?:and/or|and|or)[\s,/&-]*)?$", re.I)
_AND_GAP = re.compile(r"\band\b(?!/)|&", re.I)
_OR_GAP = re.compile(r"\bor\b|/", re.I)
# Words that introduce a list of options: "such as X, Y", "one of the following: X, Y",
# "a scripting language (X, Y)". Any one of the options is enough.
_OPTIONS_START = re.compile(
    r"\b(?:such as|e\.g\.?|like|for example|either|any of|(?:at least )?one (?:or more )?of|"
    r"at least one|one or more)|"
    r"\b(?:languages?|frameworks?|tools?|librar(?:y|ies)|platforms?|technolog(?:y|ies)|warehouses?|"
    r"databases?|providers?|systems|services|infrastructure)\b[\w\s/]{0,25}\(|"
    r"\bincluding\b(?=[^.;)]*\b(?:or|etc|similar)\b)",
    re.I,
)
# Where a list of options, or any clause, ends and a new requirement may begin.
_CLAUSE_END = re.compile(
    r"[;)]|\.(?=\s|$)|,?\s+with\b|\bas well as\b|\balongside\b|\bplus\b|"
    r"\band\s+(?:\w+\s+){0,2}?(?:familiarity|experience|knowledge|proficiency|skills?|understanding|"
    r"expertise|solid|strong|deep|good|advanced|comfort\w*|ability|(?:an )?interest|(?:at least )?one|either)\b",
    re.I,
)
_AND_WORD = re.compile(r"\band\b(?!/)", re.I)
_OR_WORD = re.compile(r"\bor\b", re.I)
# "X, Y or similar", "X, Y, etc." and "X, Y, or <a skill we do not know>".
_OPTIONS_AFTER = re.compile(
    r"^[\s,)]*(?:etc\b|\.\.\.|…|(?:and/or|or)\s+\w|and\s+(?:other\s+)?(?:similar|comparable|related|others?)\b)",
    re.I,
)
# "degree in Statistics, Machine Learning or a related field" names majors, not skills.
# The match stops at words that turn from the degree to what the candidate can do.
_ABILITY = (
    r"\b(?:with|experience|knowledge|proficien\w*|skills?|comfortable|familiar\w*|strong|solid|"
    r"expertise|fluen\w*|understanding|years?)\b"
)
_FIELD_OF_STUDY = re.compile(
    r"\b(?:degree|bachelor\S*|master[’']?s|ph\.?d\.?|BSc?|MSc?|majoring|student|enrolled)(?!\w)"
    r"(?:(?!%(stop)s)[^.;,]){0,60}?\b(?:in|of)\b"
    r"(?:(?!%(stop)s)[^.;]){0,300}?"
    r"(?:\bfields?\b|\bdisciplines?\b|\bsubjects?\b|(?=%(stop)s|[.;]|$))" % {"stop": _ABILITY},
    re.I,
)
# Without a requirements heading, only sentences that talk about the candidate count.
_ABOUT_CANDIDATE = re.compile(
    r"experience|proficien|knowledge|knows?\b|familiar|skills?\b|expertise|fluen|understanding|"
    r"\byou have\b|degree|comfortable|ability|\bneed\b|background|pursuing|enrolled|must",
    re.I,
)


class Requirements(NamedTuple):
    """What a posting asks for."""

    required: Tuple[Requirement, ...]
    preferred: FrozenSet[str]
    required_lines: Tuple[str, ...]  # raw lines, reused to read years and degrees


def html_to_text(source: str) -> str:
    """Flatten HTML to lines, marking list items with "- "."""
    text = re.sub(r"(?is)<(script|style)\b.*?(?:</\1\s*>|\Z)", "", source[:MAX_DESCRIPTION_CHARS])
    text = re.sub(r"(?i)<li\b[^<>]*>", "\n- ", text)
    text = re.sub(r"(?i)</?(?:p|div|br|ul|ol|li|h\d|tr|table|section)\b[^<>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^<>]+>", "", text)).replace("\xa0", " ")
    lines = (" ".join(line.split())[:MAX_LINE_CHARS] for line in text.split("\n"))
    # "<li><p>text</p></li>" leaves a lone dash on its own line: rejoin it.
    joined = re.sub(r"(?m)^-\n+(?=\S)", "- ", "\n".join(line for line in lines if line))
    return joined.strip()


def skills_in_text(text: str, taxonomy: Taxonomy) -> Set[str]:
    """Return every skill mentioned, ignoring structure. Used for CVs."""
    return {m.skill for m in taxonomy.find(text)}


def extract_requirements(description: str, taxonomy: Taxonomy, company: str) -> Requirements:
    """Extract required and preferred skills from a description (HTML or text)."""
    lines = html_to_text(description).split("\n")
    required_lines, preferred_lines = _split_sections(lines, taxonomy)
    own_names = {n for n in taxonomy.names if n.lower() == company.lower()}

    groups = [
        frozenset(group - own_names)
        for line in required_lines
        for group in _requirements_in_line(line, taxonomy)
    ]
    required = _drop_redundant(g for g in groups if g)
    already_required = frozenset().union(*required) if required else frozenset()
    preferred = {m.skill for line in preferred_lines for m in taxonomy.find(line)}
    return Requirements(
        required, frozenset(preferred - own_names - already_required), tuple(required_lines)
    )


def _split_sections(lines: Sequence[str], taxonomy: Taxonomy) -> Tuple[List[str], List[str]]:
    """Sort lines into required and preferred, dropping duties and benefits."""
    sections = {"required": [], "preferred": [], "other": [], "off_topic": []}
    current = "other"
    for line in lines:
        heading = _heading_kind(line, taxonomy)
        if heading:
            current = heading
            continue
        for clause in _clauses(line):
            is_optional = current in ("required", "other") and _PREFERRED_LINE.search(clause)
            sections["preferred" if is_optional else current].append(clause)
    fallback = [line for line in sections["other"] if _ABOUT_CANDIDATE.search(line)]
    return sections["required"] or fallback, sections["preferred"]


def _clauses(line: str) -> List[str]:
    """Cut a line into clauses, but only when part of it is marked optional."""
    if not _PREFERRED_LINE.search(line) or _STARTS_PREFERRED.search(line):
        return [line]
    clauses: List[str] = []
    for sentence in _SENTENCE_BREAK.split(line):
        items = _LAST_COMMA_ITEM.split(sentence)
        clauses.extend(items if _PREFERRED_LINE.search(items[-1]) else [sentence])
    return clauses


def _heading_kind(line: str, taxonomy: Taxonomy) -> str:
    """Classify a heading line, or return "" for ordinary text."""
    text = line.strip(" *:#")
    is_plain_text = (
        line.startswith("- ") or text.endswith((".", ",", ";")) or _NOT_A_HEADING.search(text)
    )
    if not text or is_plain_text or len(text.split()) > MAX_HEADING_WORDS:
        return ""
    for kind, pattern in (
        ("off_topic", _OFF_TOPIC),
        ("preferred", _PREFERRED_HEADING),
        ("required", _REQUIRED_HEADING),
        ("other", _OTHER_HEADING),
    ):
        if pattern.search(text):
            # "Experience with Python" is a requirement, not a heading.
            return "" if taxonomy.find(text) else kind
    return ""


def _requirements_in_line(line: str, taxonomy: Taxonomy) -> List[Set[str]]:
    """Group the skills of one line into requirements."""
    line = _FIELD_OF_STUDY.sub(" ; ", line)
    mentions = taxonomy.find(line)
    groups: List[Set[str]] = []
    grouped: Set[Mention] = set()
    for start, end in _option_spans(line):
        options = [m for m in mentions if start <= m.start < end and m not in grouped]
        if options:
            groups.append({m.skill for m in options})
            grouped.update(options)

    rest = [m for m in mentions if m not in grouped]
    return groups + [group for run in _list_runs(rest, line) for group in _split_run(run, line)]


def _option_spans(line: str) -> List[Tuple[int, int]]:
    """Find the stretches of a line whose skills are alternatives to each other."""
    ends = [m.start() for m in _CLAUSE_END.finditer(line)] + [len(line)]
    starts = list(_OPTIONS_START.finditer(line))
    spans = []
    for i, marker in enumerate(starts):
        limit = starts[i + 1].start() if i + 1 < len(starts) else len(line)
        spans.append((marker.end(), min([e for e in ends if e >= marker.end()] + [limit])))

    clause_start = 0
    for end in ends:
        if _is_or_list(line[clause_start:end]):
            spans.append((clause_start, end))
        clause_start = end
    return spans


def _is_or_list(clause: str) -> bool:
    """Recognise "A, something unknown, or B": with no "and", every item is an alternative."""
    comma = clause.find(",")
    return comma >= 0 and bool(_OR_WORD.search(clause, comma)) and not _AND_WORD.search(clause)


def _list_runs(mentions: Sequence[Mention], line: str) -> List[List[Mention]]:
    """Split mentions into runs that belong to the same enumeration."""
    runs: List[List[Mention]] = []
    for mention in mentions:
        if runs and _LIST_GAP.match(line[runs[-1][-1].end : mention.start]):
            runs[-1].append(mention)
        else:
            runs.append([mention])
    return runs


def _split_run(run: Sequence[Mention], line: str) -> List[Set[str]]:
    """Decide which members of an enumeration are alternatives."""
    after = line[run[-1].end : run[-1].end + SUFFIX_WINDOW]
    if _OPTIONS_AFTER.search(after):
        return [{m.skill for m in run}]

    clauses: List[List[Mention]] = [[run[0]]]
    alternatives = [False]
    for previous, mention in zip(run, run[1:]):
        gap = line[previous.end : mention.start]
        if _AND_GAP.search(gap):
            clauses.append([mention])
            alternatives.append(False)
        else:
            clauses[-1].append(mention)
            alternatives[-1] = alternatives[-1] or bool(_OR_GAP.search(gap))

    groups: List[Set[str]] = []
    for clause, is_alternative in zip(clauses, alternatives):
        skills = [m.skill for m in clause]
        groups.extend([set(skills)] if is_alternative else [{s} for s in skills])
    return groups


def _drop_redundant(groups: Iterable[Requirement]) -> Tuple[Requirement, ...]:
    """Remove duplicates and groups already satisfied by a stricter one."""
    unique = list(dict.fromkeys(groups))
    return tuple(g for g in unique if not any(other < g for other in unique))
