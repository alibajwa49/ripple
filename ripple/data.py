"""Reads data/class.json and explains any mistake in it, so a typo can't quietly change marks."""

import json

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, ValidationError, model_validator

from .engine import TAG, WORDS


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Criterion(Strict):
    name: str
    rubric: str
    can_count: list[str]
    counts: list[str] = Field(min_length=1)
    needs: list[PositiveInt] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        unknown = set(self.can_count + self.counts) - set(WORDS)
        if unknown:
            raise ValueError(f"unknown evidence: {', '.join(sorted(unknown))}")
        if not set(self.counts) <= set(self.can_count):
            raise ValueError("counts must also be in can_count")
        if self.needs != sorted(self.needs):
            raise ValueError("needs must go up")
        return self


class Script(Strict):
    id: str
    name: str
    text: str

    @model_validator(mode="after")
    def check(self):
        # Take out every good tag. Any "<" still there is a typo, or a tag inside a tag.
        if "<" in TAG.sub(r"\2", self.text):
            raise ValueError("broken or unknown tag in the text")
        return self


class ClassData(Strict):
    question: str
    criteria: dict[str, Criterion] = Field(min_length=1)
    approved: dict[str, dict[str, int]]
    scripts: list[Script] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        ids = [s.id for s in self.scripts]
        for i in ids:
            if ids.count(i) > 1:
                raise ValueError(f"two scripts have the id {i}")
        for student, marks in self.approved.items():
            if student not in ids:
                raise ValueError(f"approved mark for unknown student {student}")
            for criterion, given in marks.items():
                if criterion not in self.criteria:
                    raise ValueError(f"{student} has an approved mark for unknown criterion {criterion}")
                if not 0 <= given <= len(self.criteria[criterion].needs):
                    raise ValueError(f"{student}'s approved {criterion} mark, {given}, is outside the rubric")
        return self


def load(path) -> dict:
    try:
        raw = json.loads(path.read_text())
        ClassData.model_validate(raw)
    except FileNotFoundError:
        raise ValueError(f"{path} was not found") from None
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.name} is not valid JSON: {error}") from None
    except ValidationError as error:
        problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}".removeprefix(": ") for e in error.errors()]
        raise ValueError(f"{path.name} has a mistake:\n  " + "\n  ".join(p.replace("Value error, ", "") for p in problems)) from None
    return raw
