"""Ripple's marking logic. Plain functions: no web code, no AI and no stored state.

Two things are kept apart:
  - what is in a script (tagged evidence, which an AI would find)
  - what the teacher's standard says it is worth (a rule the teacher can read and change)
"""

import re
from dataclasses import dataclass, replace
from itertools import accumulate

TAG = re.compile(r"<(claim|quote|paraphrase|effect|link)>(.*?)</\1>", re.S)
WORDS = {
    "claim": "claims",
    "quote": "quotes",
    "paraphrase": "specific references to the play",
    "effect": "explanations of effect",
    "link": "links to the question",
}


@dataclass(frozen=True)
class Rule:
    """A mark is the number of `needs` that the script reaches."""

    counts: frozenset  # kinds of evidence that count
    needs: tuple  # needs[0] is how many are needed for 1 mark, and so on
    can_count: frozenset  # kinds a teacher may choose to count


@dataclass(frozen=True)
class Option:
    id: str
    text: str
    rule: Rule | None  # None means "only this student"


def find_evidence(tagged: str) -> list[tuple[str, str]]:
    return [(m[1], m[2]) for m in TAG.finditer(tagged)]


def mark(rule: Rule, evidence: list[tuple[str, str]]) -> int:
    found = sum(kind in rule.counts for kind, _ in evidence)
    return sum(found >= n for n in rule.needs)


def one_step_changes(rule: Rule) -> list[Option]:
    """Every rule that is one small, explainable step away from this one."""
    options = []
    for kind in sorted(rule.can_count - rule.counts):
        options.append(Option(f"add-{kind}", f"Also count {WORDS[kind]}", replace(rule, counts=rule.counts | {kind})))
    if len(rule.counts) > 1:
        for kind in sorted(rule.counts):
            options.append(Option(f"drop-{kind}", f"Stop counting {WORDS[kind]}", replace(rule, counts=rule.counts - {kind})))
    for i, n in enumerate(rule.needs):
        for new in (n - 1, n + 1):
            needs = rule.needs[:i] + (new,) + rule.needs[i + 1 :]
            in_order = tuple(accumulate(needs, max)) == needs
            if new >= 1 and in_order:
                marks = f"{i + 1} mark{'s' if i else ''}"
                options.append(Option(f"need-{i + 1}-{new}", f"Give {marks} for {new} instead of {n}", replace(rule, needs=needs)))
    return options


def preview(rule: Rule, evidence: dict, approved: dict, script: str, new_mark: int) -> list[dict]:
    """What could the teacher mean by this correction, and who else would each meaning affect?

    `evidence` maps script -> evidence. `approved` maps script -> mark the teacher has
    already approved for this criterion. Approved marks are never changed, only flagged.
    """
    if mark(rule, evidence[script]) == new_mark:
        # The standard already gives this mark, so nothing about it needs to change.
        same = only_this(rule, evidence, approved, script, new_mark)
        return [same | {"id": "current-standard", "text": "Go back to the current standard"}]

    results = []
    for option in one_step_changes(rule):
        if mark(option.rule, evidence[script]) != new_mark:
            continue  # this meaning does not explain the correction
        changes, conflicts = [], []
        for other, found in evidence.items():
            if other == script:
                continue
            after = mark(option.rule, found)
            if other in approved:
                before = approved[other]
                if after != before and mark(rule, found) == before:
                    conflicts.append({"script": other, "approved": before, "would_be": after})
            elif after != mark(rule, found):
                changes.append({"script": other, "before": mark(rule, found), "after": after})
        results.append({"id": option.id, "text": option.text, "changes": changes, "conflicts": conflicts})

    # Fewest broken promises first, then the smallest effect on the class.
    results.sort(key=lambda r: (len(r["conflicts"]), len(r["changes"]), r["id"]))
    results.append(only_this(rule, evidence, approved, script, new_mark))
    return results


def only_this(rule, evidence, approved, script, new_mark) -> dict:
    """Changing one student alone is allowed, but show who has the same evidence and a different mark."""

    def amount(s):
        return sum(kind in rule.can_count for kind, _ in evidence[s]), sum(kind in rule.counts for kind, _ in evidence[s])

    unequal = [
        {"script": s, "mark": approved.get(s, mark(rule, evidence[s]))}
        for s in evidence
        if s != script and amount(s) == amount(script) and approved.get(s, mark(rule, evidence[s])) != new_mark
    ]
    return {"id": "only-this", "text": "Change this student only", "changes": [], "conflicts": [], "unequal": unequal}


def describe(rule: Rule) -> str:
    kinds = " or ".join(WORDS[k] for k in sorted(rule.counts, key=list(WORDS).index))
    steps = ", ".join(f"{i} mark{'s' if i > 1 else ''} for {n}" for i, n in enumerate(rule.needs, 1))
    return f"Counts {kinds}: {steps}."
