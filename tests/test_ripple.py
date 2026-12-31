import importlib
import json
import random
import time

import pytest
from fastapi.testclient import TestClient

from ripple import app as web
from ripple.data import load
from ripple.engine import Rule, mark, one_step_changes, preview
from ripple.state import DATA, ClassState

RAW = json.loads(DATA.read_text())


@pytest.fixture
def state():
    return ClassState()


@pytest.fixture
def client():
    web.state = ClassState()
    with TestClient(web.app) as c:
        yield c


def by_id(options):
    return {o["id"]: o for o in options}


# --- marking ---


def test_mark_at_each_limit():
    rule = Rule(frozenset({"quote"}), (1, 2, 3), frozenset({"quote"}))
    assert [mark(rule, [("quote", "x")] * n) for n in range(5)] == [0, 1, 2, 3, 3]


def test_starting_standard_agrees_with_every_approved_mark(state):
    for script, marks in RAW["approved"].items():
        for criterion, approved in marks.items():
            assert mark(state.rules[criterion], state.evidence[script]) == approved


def test_all_evidence_is_really_in_the_script(state):
    for s in state.view()["scripts"]:
        shown = "".join(p["text"] for p in s["parts"])
        assert "<" not in shown
        assert all(words in shown for _, words in state.evidence[s["id"]])


def test_one_step_rules_stay_sensible(state):
    for rule in state.rules.values():
        for option in one_step_changes(rule):
            assert option.rule != rule
            assert option.rule.counts and option.rule.counts <= option.rule.can_count
            assert min(option.rule.needs) >= 1 and list(option.rule.needs) == sorted(option.rule.needs)


# --- preview ---


def test_the_demo_correction(state):
    options = state.preview("mia", "evidence", 2)
    assert [o["id"] for o in options] == ["add-paraphrase", "need-2-1", "only-this"]
    o = by_id(options)
    assert {c["script"]: (c["before"], c["after"]) for c in o["add-paraphrase"]["changes"]} == {
        "noah": (1, 2), "zoe": (1, 2), "eli": (0, 2), "tess": (0, 1),
    }
    assert o["add-paraphrase"]["conflicts"] == []
    assert o["need-2-1"]["conflicts"] == [{"script": "leo", "approved": 1, "would_be": 2}]
    assert [u["script"] for u in o["only-this"]["unequal"]] == ["noah", "zoe"]


def test_every_standard_offered_explains_the_correction(state):
    for script in state.scripts:
        for criterion, rule in state.rules.items():
            for new in range(len(rule.needs) + 1):
                if new == state.current(script, criterion):
                    continue
                offered = by_id(state.preview(script, criterion, new))
                for option in one_step_changes(rule):
                    explains = mark(option.rule, state.evidence[script]) == new
                    assert (option.id in offered) == explains


def test_preview_changes_nothing(state):
    before = state.view()
    state.preview("mia", "evidence", 2)
    assert state.view() == before


def test_order_puts_broken_promises_last():
    rule = Rule(frozenset({"quote"}), (1, 2), frozenset({"quote", "paraphrase"}))
    q, p = ("quote", "x"), ("paraphrase", "y")
    evidence = {"a": [q, p], "b": [q], "c": [q, p], "d": [q, p]}
    options = preview(rule, evidence, {"b": 1}, "a", 2)
    assert [o["id"] for o in options] == ["add-paraphrase", "need-2-1", "only-this"]


def test_going_back_to_the_current_standard(state):
    state.apply("mia", "evidence", 2, "only-this", 1)
    rules, before = dict(state.rules), {s: state.current(s, "evidence") for s in state.scripts}
    options = state.preview("mia", "evidence", 1)
    assert [o["id"] for o in options] == ["current-standard"]
    assert options[0]["changes"] == options[0]["conflicts"] == []
    state.apply("mia", "evidence", 1, "current-standard", state.version)
    assert state.rules == rules
    assert {s: state.current(s, "evidence") for s in state.scripts} == before | {"mia": 1}


def test_how_many_corrections_no_single_change_explains(state):
    """The README gives these numbers."""
    offered = [
        [o["id"] for o in state.preview(s, c, new)]
        for s in state.scripts for c in state.rules for new in range(4) if new != state.current(s, c)
    ]
    assert len(offered) == 108
    assert offered.count(["only-this"]) == 47


# --- applying ---


def test_apply_matches_the_preview_and_keeps_approved_marks(state):
    options = by_id(state.preview("mia", "evidence", 2))
    for option_id in ("add-paraphrase", "need-2-1"):
        fresh = ClassState()
        before = {s: fresh.current(s, "evidence") for s in fresh.scripts}
        fresh.apply("mia", "evidence", 2, option_id, fresh.version)
        expected = before | {"mia": 2} | {c["script"]: c["after"] for c in options[option_id]["changes"]}
        assert {s: fresh.current(s, "evidence") for s in fresh.scripts} == expected
        assert fresh.current("leo", "evidence") == 1


def test_only_this_leaves_the_standard_alone(state):
    rules = dict(state.rules)
    state.apply("mia", "evidence", 2, "only-this", 1)
    assert state.rules == rules and state.current("mia", "evidence") == 2


def test_undo_restores_everything_but_not_old_previews(state):
    before = state.view()
    state.apply("mia", "evidence", 2, "add-paraphrase", 1)
    state.undo()
    assert state.view() | {"version": 0} == before | {"version": 0}
    assert state.version == 3


@pytest.mark.parametrize("seed", range(20))
def test_many_corrections_then_many_undos(seed):
    """Random corrections, including to marks already approved. Every option must keep its promises."""
    pick, state, seen = random.Random(seed), ClassState(), []
    for _ in range(12):
        script, criterion = pick.choice(list(state.scripts)), pick.choice(list(state.rules))
        new = pick.choice([m for m in range(4) if m != state.current(script, criterion)])
        before = state.view()
        marks = {s["id"]: s["marks"] for s in before["scripts"]}
        seen.append(before)
        for option in state.preview(script, criterion, new):
            state.apply(script, criterion, new, option["id"], state.version)
            expected = {s: dict(m) for s, m in marks.items()}
            expected[script][criterion] = new
            for change in option["changes"]:
                assert criterion not in state.approved.get(change["script"], {})
                expected[change["script"]][criterion] = change["after"]
            assert {s["id"]: s["marks"] for s in state.view()["scripts"]} == expected
            state.undo()
        choice = pick.choice(state.preview(script, criterion, new))
        state.apply(script, criterion, new, choice["id"], state.version)
    for before in reversed(seen):
        state.undo()
        assert state.view() | {"version": 0} == before | {"version": 0}


# --- web ---


def test_old_preview_is_refused(client):
    body = {"script": "mia", "criterion": "evidence", "mark": 2, "option": "add-paraphrase", "version": 1}
    assert client.post("/api/apply", json=body).status_code == 200
    again = body | {"script": "ruby", "mark": 2}
    assert client.post("/api/apply", json=again).status_code == 409


@pytest.mark.parametrize(
    "change, code",
    [
        ({"script": "nobody"}, 404),
        ({"criterion": "spelling"}, 404),
        ({"mark": 9}, 400),
        ({"mark": -1}, 400),
        ({"mark": 1}, 400),
        ({"mark": "2"}, 422),
        ({"mark": 1.5}, 422),
        ({"extra": True}, 422),
    ],
)
def test_bad_requests(client, change, code):
    body = {"script": "mia", "criterion": "evidence", "mark": 2} | change
    assert client.post("/api/preview", json=body).status_code == code


def test_option_must_explain_the_correction(client):
    body = {"script": "mia", "criterion": "evidence", "mark": 2, "option": "need-3-2", "version": 1}
    assert client.post("/api/apply", json=body).status_code == 400


def test_undo_with_no_history(client):
    assert client.post("/api/undo", json={"version": 1}).status_code == 400


def test_page_loads(client):
    assert "Ripple" in client.get("/").text


# --- two tabs ---


def test_old_preview_is_refused_after_a_reset(client):
    first = {"script": "mia", "criterion": "evidence", "mark": 2, "option": "add-paraphrase", "version": 1}
    old = client.post("/api/apply", json=first).json()["version"]  # tab A previews now
    now = client.post("/api/reset", json={"version": old}).json()["version"]  # tab B starts again
    other = {"script": "leo", "criterion": "argument", "mark": 2, "option": "only-this", "version": now}
    client.post("/api/apply", json=other)
    choice = {"script": "ruby", "criterion": "evidence", "mark": 2, "option": "need-2-1", "version": old}
    assert client.post("/api/apply", json=choice).status_code == 409


@pytest.mark.parametrize("action", ["undo", "reset"])
def test_an_old_tab_cannot_remove_a_change_it_never_showed(client, action):
    body = {"script": "mia", "criterion": "evidence", "mark": 2, "option": "add-paraphrase", "version": 1}
    after = client.post("/api/apply", json=body).json()
    assert client.post(f"/api/{action}", json={"version": 1}).status_code == 409
    assert client.get("/api/class").json() == after
    assert client.post(f"/api/{action}", json={"version": after["version"]}).status_code == 200


def test_a_restart_never_reuses_a_version():
    importlib.reload(web)
    before = web.state.version
    time.sleep(0.01)
    importlib.reload(web)
    assert web.state.version > before


# --- mistakes in class.json ---


@pytest.mark.parametrize(
    "old, new, message",
    [
        ('"scripts": [', '"scripts": [,', "line 14"),
        ('"question":', '"qestion":', "question: Field required"),
        ('"counts": ["quote"]', '"counts": ["qoute"]', "criteria.evidence: unknown evidence: qoute"),
        ('"counts": ["quote"]', '"counts": ["claim"]', "criteria.evidence: counts must also be in can_count"),
        ('"counts": ["quote"]', '"counts": []', "criteria.evidence.counts"),
        ('"needs": [1, 2, 3]', '"needs": [3, 2, 1]', "criteria.argument: needs must go up"),
        ('"needs": [1, 2, 3]', '"needs": [0, 2, 3]', "criteria.argument.needs.0"),
        ('"id": "noah"', '"id": "mia"', "two scripts have the id mia"),
        ("</claim> Juliet worries", " Juliet worries", "scripts.0: broken or unknown tag"),
        ("<claim>Romeo and", "<clam>Romeo and", "scripts.1: broken or unknown tag"),
        ('"leo": {', '"leoo": {', "approved mark for unknown student leoo"),
        ('"leo": {"argument"', '"leo": {"argumnt"', "unknown criterion argumnt"),
        ('"leo": {"argument": 1', '"leo": {"argument": 9', "leo's approved argument mark, 9, is outside"),
    ],
)
def test_mistakes_in_the_data_are_explained(tmp_path, old, new, message):
    text = DATA.read_text()
    assert old in text
    path = tmp_path / "class.json"
    path.write_text(text.replace(old, new, 1))
    with pytest.raises(ValueError) as error:
        load(path)
    assert "class.json" in str(error.value) and message in str(error.value)


def test_missing_data_file(tmp_path):
    with pytest.raises(ValueError, match="not found"):
        load(tmp_path / "class.json")
