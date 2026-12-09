"""Preppy API server."""

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import assistant, db, interviewer
from .ingest import import_source
from .llm import LLMError
from .runner import run_code

app = FastAPI(title="Preppy")
db.init()


def _session_or_404(sid: int) -> dict:
    s = db.get_session(sid)
    if not s:
        raise HTTPException(404, "Session not found")
    return s


# --- questions ---

@app.get("/api/questions")
def list_questions():
    return [
        {k: q[k] for k in ("id", "title", "company", "summary", "source_name", "created_at")}
        | {"part_count": len(q["parts"])}
        for q in db.list_questions()
    ]


@app.get("/api/questions/{qid}")
def get_question(qid: int):
    q = db.get_question(qid)
    if not q:
        raise HTTPException(404, "Question not found")
    return q


class QuestionUpdate(BaseModel):
    title: str | None = None
    company: str | None = None
    summary: str | None = None
    parts: list[dict] | None = None


@app.put("/api/questions/{qid}")
def update_question(qid: int, body: QuestionUpdate):
    db.update_question(qid, body.model_dump(exclude_none=True))
    return db.get_question(qid)


@app.delete("/api/questions/{qid}")
def delete_question(qid: int):
    db.delete_question(qid)
    return {"ok": True}


@app.post("/api/questions/import")
async def import_questions(
    file: UploadFile | None = File(None),
    text: str | None = Form(None),
    company: str | None = Form(None),
):
    if file is not None:
        name, data = file.filename or "upload.txt", await file.read()
    elif text:
        name, data = "pasted.md", text.encode()
    else:
        raise HTTPException(400, "Upload a file or paste text.")
    try:
        ids = await import_source(name, data, company or None)
    except LLMError as e:
        raise HTTPException(502, str(e))
    if not ids:
        raise HTTPException(422, "No coding questions were found in that material.")
    return {"ids": ids}


# --- sessions ---

@app.get("/api/sessions")
def list_sessions():
    return [
        {k: s[k] for k in ("id", "question_id", "title", "company", "stage", "part_index", "started_at", "ended_at")}
        | {"score": s["feedback"]["overall_score"] if s["feedback"] else None}
        for s in db.list_sessions()
    ]


class NewSession(BaseModel):
    question_id: int
    ai_assist: bool = False


@app.post("/api/sessions")
def create_session(body: NewSession):
    q = db.get_question(body.question_id)
    if not q:
        raise HTTPException(404, "Question not found")
    sid = db.create_session(q["id"], q["parts"][0]["starter_code"], body.ai_assist)
    return interviewer.session_state(sid)


@app.get("/api/sessions/{sid}")
def get_session(sid: int):
    _session_or_404(sid)
    return interviewer.session_state(sid)


class Turn(BaseModel):
    text: str | None = None  # None = the opening turn
    code: str
    scratchpad: str = ""


@app.post("/api/sessions/{sid}/message")
async def send_message(sid: int, body: Turn):
    _session_or_404(sid)
    return StreamingResponse(
        interviewer.take_turn(sid, body.text, body.code, body.scratchpad),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class Workspace(BaseModel):
    code: str
    scratchpad: str = ""


@app.put("/api/sessions/{sid}/workspace")
def save_workspace(sid: int, body: Workspace):
    _session_or_404(sid)
    db.update_session(sid, code=body.code, scratchpad=body.scratchpad)
    return {"ok": True}


class AssistToggle(BaseModel):
    enabled: bool


@app.post("/api/sessions/{sid}/assist/toggle")
def toggle_assist(sid: int, body: AssistToggle):
    _session_or_404(sid)
    db.update_session(sid, ai_assist=int(body.enabled))
    return interviewer.session_state(sid)


class AssistTurn(BaseModel):
    text: str
    code: str


@app.post("/api/sessions/{sid}/assist")
async def assist(sid: int, body: AssistTurn):
    s = _session_or_404(sid)
    if not s["ai_assist"]:
        raise HTTPException(400, "AI assist is off for this interview")
    return StreamingResponse(
        assistant.take_turn(sid, body.text, body.code),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class Pause(BaseModel):
    paused: bool


@app.post("/api/sessions/{sid}/pause")
def pause(sid: int, body: Pause):
    _session_or_404(sid)
    interviewer.set_paused(sid, body.paused)
    return interviewer.session_state(sid)


class Run(BaseModel):
    code: str
    mode: str = "run"  # "run" | "test"


@app.post("/api/sessions/{sid}/run")
async def run(sid: int, body: Run):
    s = _session_or_404(sid)
    tests = None
    if body.mode == "test":
        q = db.get_question(s["question_id"])
        tests = q["parts"][s["part_index"]]["tests"]
    result = await run_in_threadpool(run_code, body.code, tests)
    result["mode"] = body.mode
    db.update_session(sid, code=body.code, last_run=result)
    return result


@app.post("/api/sessions/{sid}/feedback")
async def feedback(sid: int):
    _session_or_404(sid)
    try:
        return await interviewer.generate_feedback(sid)
    except LLMError as e:
        raise HTTPException(502, str(e))
