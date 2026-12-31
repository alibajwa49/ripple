import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, StrictInt

from .state import ClassState, Stale

app = FastAPI(title="Ripple")
try:
    # Starting from the clock means a page left open across a restart can't match by chance.
    state = ClassState(version=int(time.time() * 1000))
except ValueError as error:
    raise SystemExit(f"Ripple can't start. {error}") from None
PAGE = Path(__file__).parent.parent / "web" / "index.html"


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    script: str
    criterion: str
    mark: StrictInt


class Choice(Correction):
    option: str
    version: StrictInt


class Seen(BaseModel):
    """The version of the class that the page was showing."""

    model_config = ConfigDict(extra="forbid")
    version: StrictInt


@app.exception_handler(Stale)
async def stale(_: Request, error: Stale):
    return JSONResponse({"error": str(error)}, status_code=409)


@app.exception_handler(KeyError)
async def unknown(_: Request, error: KeyError):
    return JSONResponse({"error": error.args[0]}, status_code=404)


@app.exception_handler(ValueError)
async def invalid(_: Request, error: ValueError):
    return JSONResponse({"error": str(error)}, status_code=400)


@app.get("/")
async def page():
    return FileResponse(PAGE)


# These are async with no awaits inside, so each one finishes before the next starts.
@app.get("/api/class")
async def get_class():
    return state.view()


@app.post("/api/preview")
async def preview(c: Correction):
    return {"version": state.version, "options": state.preview(c.script, c.criterion, c.mark)}


@app.post("/api/apply")
async def apply(c: Choice):
    state.apply(c.script, c.criterion, c.mark, c.option, c.version)
    return state.view()


@app.post("/api/undo")
async def undo(seen: Seen):
    state.check_version(seen.version)
    state.undo()
    return state.view()


@app.post("/api/reset")
async def reset(seen: Seen):
    global state
    state.check_version(seen.version)
    state = ClassState(state.version + 1)
    return state.view()
