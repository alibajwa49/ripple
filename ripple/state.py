"""One class, held in memory. A real product would keep this in a database."""

from pathlib import Path

from .data import load
from .engine import TAG, Rule, describe, find_evidence, mark, one_step_changes, preview

DATA = Path(__file__).parent.parent / "data" / "class.json"


class Stale(Exception):
    """The class changed after the page was drawn."""


class ClassState:
    def __init__(self, version=1):
        raw = load(DATA)
        self.question = raw["question"]
        self.info = raw["criteria"]
        self.scripts = {s["id"]: s for s in raw["scripts"]}
        self.evidence = {s["id"]: find_evidence(s["text"]) for s in raw["scripts"]}
        self.rules = {
            c: Rule(frozenset(r["counts"]), tuple(r["needs"]), frozenset(r["can_count"]))
            for c, r in raw["criteria"].items()
        }
        self.approved = raw["approved"]
        self.version = version  # goes up with every change and is never reused
        self.history = []

    def approved_for(self, criterion):
        return {s: marks[criterion] for s, marks in self.approved.items() if criterion in marks}

    def current(self, script, criterion):
        fixed = self.approved.get(script, {}).get(criterion)
        return fixed if fixed is not None else mark(self.rules[criterion], self.evidence[script])

    def check(self, script, criterion, new_mark):
        if script not in self.scripts or criterion not in self.rules:
            raise KeyError("Unknown student or criterion")
        if not 0 <= new_mark <= len(self.rules[criterion].needs):
            raise ValueError("That mark is outside the rubric")
        if new_mark == self.current(script, criterion):
            raise ValueError("That is already the mark")

    def check_version(self, version):
        """Refuse a change from a page that is out of date: the teacher would be acting on something they can't see."""
        if version != self.version:
            raise Stale("The class has changed since this page was drawn. Try again.")

    def preview(self, script, criterion, new_mark):
        self.check(script, criterion, new_mark)
        approved = {s: m for s, m in self.approved_for(criterion).items() if s != script}
        return preview(self.rules[criterion], self.evidence, approved, script, new_mark)

    def apply(self, script, criterion, new_mark, option_id, version):
        self.check_version(version)
        if option_id not in {o["id"] for o in self.preview(script, criterion, new_mark)}:
            raise ValueError("That option does not explain this correction")
        self.history.append((dict(self.rules), {s: dict(m) for s, m in self.approved.items()}))
        for option in one_step_changes(self.rules[criterion]):
            if option.id == option_id:
                self.rules[criterion] = option.rule
        self.approved.setdefault(script, {})[criterion] = new_mark
        self.version += 1

    def undo(self):
        if not self.history:
            raise ValueError("Nothing to undo")
        self.rules, self.approved = self.history.pop()
        self.version += 1  # an old preview must not become valid again

    def view(self):
        return {
            "version": self.version,
            "question": self.question,
            "can_undo": bool(self.history),
            "criteria": [
                {"id": c, "name": i["name"], "rubric": i["rubric"], "max": len(self.rules[c].needs), "standard": describe(self.rules[c])}
                for c, i in self.info.items()
            ],
            "scripts": [
                {
                    "id": s,
                    "name": d["name"],
                    "parts": split_parts(d["text"]),
                    "marks": {c: self.current(s, c) for c in self.rules},
                    "approved": sorted(self.approved.get(s, {})),
                }
                for s, d in self.scripts.items()
            ],
        }


def split_parts(tagged):
    parts, at = [], 0
    for m in TAG.finditer(tagged):
        if m.start() > at:
            parts.append({"kind": None, "text": tagged[at : m.start()]})
        parts.append({"kind": m[1], "text": m[2]})
        at = m.end()
    if at < len(tagged):
        parts.append({"kind": None, "text": tagged[at:]})
    return parts
