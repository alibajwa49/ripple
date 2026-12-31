# Ripple

**See who else a marking correction affects before you save it.**

A teacher changes Mia's Evidence mark from 1 to 2. That could mean several things:

- "Specific references to the play should count, not only quotes."
- "One quote is enough for 2 marks."
- "Only Mia. Leave everyone else."

Ripple works out which meanings fit the correction. For each one it shows whose mark would change, and which marks the teacher has already approved that it would go against. The teacher picks one, and can undo it.

![Ripple in use](demo.gif)

## Why I built it

Rubrics use vague words, and a teacher's correction can mean more than one thing. If a marking tool learns from that correction, the teacher should be able to see what it would change for everyone else first. I wanted to find out what that could look like, so I built a small version.

## Run it

You need Python 3.10 or newer. There is no API key and no database.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn ripple.app:app
```

Open http://localhost:8000. To run the tests: `python -m pytest`

## Try this

1. Mia is open. Press **+** next to Evidence.
2. The first option changes four other students and goes against no approved marks.
3. The second also changes four, but goes against Leo's approved mark: he has one quote and was given 1.
4. The third changes only Mia, but Noah and Zoe have the same amount of evidence and would stay on 1.
5. Choose the first. Check the new standard under Evidence, then press **Undo last change**.
6. Open Eli and press **+** next to Evidence three times, to give 3. No single small change explains it, and the page says so.

## How it works

| File | What it does |
| --- | --- |
| `ripple/engine.py` | The marking logic. Start here. |
| `ripple/data.py` | Reads the class data and explains any mistake in it at startup |
| `ripple/state.py` | Holds the class, applies a choice, undoes it |
| `ripple/app.py` | The FastAPI routes |
| `web/index.html` | The page |
| `data/class.json` | The rubric, scripts, evidence tags and approved marks |

What is *in* a script is kept apart from what it is *worth*. Evidence is tagged in the text ("this is a quote"). The standard is a rule a teacher can read ("counts quotes: 2 marks for 2"). A correction changes the rule, not the evidence, so the whole class can be marked again instantly and with the same result every time.

To explain a correction, `one_step_changes` lists every rule one small step away, and `preview` keeps those that give the teacher's new mark. Options that go against the fewest approved marks come first. If the current standard already gives the new mark, the only option is to go back to it, which changes nobody else.

Two safety rules: an approved mark never changes unless the teacher corrects it, and a page that is out of date can't change anything. Every change, undo and reset says which version of the class it was looking at. If that isn't the latest, Ripple refuses and shows the latest.

## What it doesn't do

- **It doesn't use AI.** I tagged the evidence in advance. In a real product a model would find it, and could get it wrong.
- **It only counts evidence.** It can't tell a strong quote from a weak one. Real standards need that.
- **It looks one step away.** In the starting class, no single small change explains 47 of the 108 possible corrections. The page says so, and the only option is "Change this student only".
- **The data is made up.** The 12 scripts and all the marks were written for this demo, so it shows the idea and says nothing about accuracy.
- **It's for one person on one computer.** There is no sign-in, and everything resets when it restarts.

## What I'd test next

With real marked classes: when a teacher corrects one script, how often does the meaning they pick predict their marks on the scripts they haven't seen yet? That would show whether this beats adding the corrected script as another example.

Built by Ali Bajwa with help from Claude.
