"""The skill vocabulary: names, spellings, and which skills imply others."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Mapping, NamedTuple, Pattern, Tuple

SKILLS_FILE = Path(__file__).with_name("skills.json")


class Mention(NamedTuple):
    """A skill found in text, with its position."""

    start: int
    end: int
    skill: str


@dataclass(frozen=True)
class Taxonomy:
    """Recognises skills in text and expands a skill set with what it implies."""

    names: FrozenSet[str]
    implies: Mapping[str, FrozenSet[str]]
    _by_alias: Mapping[str, str]
    _alias_pattern: Pattern[str]
    _case_skills: Tuple[str, ...]  # skill of each numbered group in _case_pattern
    _case_pattern: Pattern[str]

    def find(self, text: str) -> List[Mention]:
        """Return non-overlapping mentions in reading order, longest match first."""
        # Case-insensitive matching accepts letters such as "İ" that lower() does not map
        # back to ASCII, so a match may have no alias.
        aliases = ((m, self._by_alias.get(_normalize(m.group()))) for m in self._alias_pattern.finditer(text))
        found = [Mention(m.start(), m.end(), skill) for m, skill in aliases if skill]
        found.extend(
            Mention(m.start(), m.end(), self._case_skills[m.lastindex - 1])
            for m in self._case_pattern.finditer(text)
        )

        kept: List[Mention] = []
        for mention in sorted(found, key=lambda m: (m.start, -m.end)):
            if not kept or mention.start >= kept[-1].end:
                kept.append(mention)
        return kept

    def expand(self, skills: Iterable[str]) -> FrozenSet[str]:
        """Return the skills plus everything they imply, transitively."""
        known = frozenset(skills)
        while True:
            grown = known.union(*(self.implies.get(s, frozenset()) for s in known))
            if grown == known:
                return known
            known = grown


def _normalize(text: str) -> str:
    return re.sub(r"[\s-]+", " ", text.lower())


def _alias_regex(alias: str) -> str:
    """Match an alias as a whole word; spaces and hyphens are interchangeable."""
    return r"[\s-]+".join(re.escape(part) for part in re.split(r"[\s-]+", alias))


def _alternation(aliases: Iterable[str]) -> str:
    """Join aliases, longest first, bucketed by first letter.

    Buckets let the regex engine reject most positions after one character
    instead of trying every alias.
    """
    ordered = sorted(aliases, key=lambda a: (a[0], -len(a), a))
    buckets = (
        "%s(?:%s)" % (re.escape(letter), "|".join(_alias_regex(a)[len(re.escape(letter)) :] for a in group))
        for letter, group in groupby(ordered, key=lambda a: a[0])
    )
    return "|".join(buckets)


def load_taxonomy(path: Path = SKILLS_FILE) -> Taxonomy:
    """Load the vocabulary from JSON."""
    raw: Dict[str, dict] = json.loads(path.read_text(encoding="utf-8"))
    by_alias: Dict[str, str] = {}
    case_patterns: List[Tuple[str, str]] = []
    for name, entry in raw.items():
        patterns = entry.get("patterns", [])
        # A name with explicit patterns is an ordinary word too ("Go", "R", "Excel"),
        # so it must not be matched case-insensitively.
        aliases = entry.get("aliases", []) + ([] if patterns else [name])
        by_alias.update({_normalize(a): name for a in aliases})
        case_patterns.extend((name, p) for p in patterns)

    return Taxonomy(
        names=frozenset(raw),
        implies={name: frozenset(entry.get("implies", ())) for name, entry in raw.items()},
        _by_alias=by_alias,
        _alias_pattern=re.compile(r"(?<![\w+#.])(?:%s)(?![\w+#])" % _alternation(by_alias), re.IGNORECASE),
        _case_skills=tuple(name for name, _ in case_patterns),
        # Every such name starts with a capital (or "transformers"): skip other positions quickly.
        _case_pattern=re.compile("(?=[A-Zt])(?:%s)" % "|".join("(%s)" % p for _, p in case_patterns)),
    )
