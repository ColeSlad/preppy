"""The interview loop: stream the interviewer's replies and handle its tool calls."""

import json
import time
from typing import AsyncIterator

from . import db
from .llm import BETAS, MODEL, client, structured_call
from .prompts import FEEDBACK, FEEDBACK_SCHEMA, interviewer_system

STAGES = ["clarify", "design", "implement", "test"]

TOOLS = [
    {
        "name": "advance_stage",
        "description": "Move the candidate to another stage of the current part. "
        "Call this when the current stage's goal is met.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "stage": {"type": "string", "enum": STAGES},
                "reason": {"type": "string", "description": "Brief, for the log."},
            },
            "required": ["stage", "reason"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reveal_next_part",
        "description": "Reveal the next part of the question to the candidate once the "
        "current part is solved and tested. Returns the new part.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "end_interview",
        "description": "End the interview after the last part, or when the candidate asks to stop.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
]

START_MESSAGE = (
    "(The candidate has just joined the call. Greet them briefly, introduce yourself "
    "with a first name, and present Part 1 of the question in your own words. Then "
    "invite their clarifying questions.)"
)


def visible_parts(question: dict, part_index: int) -> list[dict]:
    """The parts the candidate can see, without private notes or test bodies."""
    return [
        {
            "index": p["index"],
            "prompt": p["prompt"],
            "constraints": p["constraints"],
            "examples": p["examples"],
            "starter_code": p["starter_code"],
            "test_count": len(p["tests"]),
        }
        for p in question["parts"][: part_index + 1]
    ]


def session_state(sid: int) -> dict:
    s = db.get_session(sid)
    q = db.get_question(s["question_id"])
    return {
        "id": s["id"],
        "question": {"id": q["id"], "title": q["title"], "company": q["company"], "part_count": len(q["parts"])},
        "stage": s["stage"],
        "part_index": s["part_index"],
        "parts": visible_parts(q, s["part_index"]),
        "code": s["code"],
        "scratchpad": s["scratchpad"],
        "last_run": s["last_run"],
        "feedback": s["feedback"],
        "started_at": s["started_at"],
        "ended_at": s["ended_at"],
        "paused_at": s["paused_at"],
        "paused_secs": s["paused_secs"],
        "ai_assist": bool(s["ai_assist"]),
        "transcript": db.get_transcript(sid),
        "assist_transcript": db.get_transcript(sid, "assistant"),
    }


def _format_run(run: dict | None) -> str:
    if not run:
        return "(nothing run yet)"
    lines = [f"mode: {run['mode']}"]
    if run["timed_out"]:
        lines.append("TIMED OUT")
    if run["stdout"]:
        lines.append("stdout:\n" + run["stdout"][-3000:])
    if run["stderr"]:
        lines.append("stderr:\n" + run["stderr"][-3000:])
    if run["tests"] is not None:
        passed = sum(t["passed"] for t in run["tests"])
        lines.append(f"tests: {passed}/{len(run['tests'])} passed")
        lines += [f"  FAIL {t['test']} -> {t['error']}" for t in run["tests"] if not t["passed"]]
    return "\n".join(lines)


def elapsed_seconds(s: dict) -> float:
    """Interview time so far, excluding time spent paused."""
    stop = min(t for t in (s["ended_at"], s["paused_at"], time.time()) if t is not None)
    return max(0.0, stop - s["started_at"] - s["paused_secs"])


def set_paused(sid: int, paused: bool):
    s = db.get_session(sid)
    if paused and s["paused_at"] is None and s["ended_at"] is None:
        db.update_session(sid, paused_at=time.time())
    elif not paused and s["paused_at"] is not None:
        db.update_session(sid, paused_at=None, paused_secs=s["paused_secs"] + time.time() - s["paused_at"])


def _assist_log(entries: list[dict]) -> str:
    return "\n\n".join(f"{'Candidate' if m['role'] == 'user' else 'Assistant'}: {m['display']}" for m in entries)


def _workspace(s: dict, part_count: int, assist: list[dict]) -> str:
    elapsed = int(elapsed_seconds(s) // 60)
    activity = f"<assistant_activity>\n{_assist_log(assist) or '(none)'}\n</assistant_activity>\n" if s["ai_assist"] else ""
    return (
        f"<workspace stage=\"{s['stage']}\" part=\"{s['part_index'] + 1}/{part_count}\" "
        f"elapsed_minutes=\"{elapsed}\" ai_assist=\"{'on' if s['ai_assist'] else 'off'}\">\n"
        f"{activity}"
        f"<code>\n{s['code']}\n</code>\n"
        f"<scratchpad>\n{s['scratchpad']}\n</scratchpad>\n"
        f"<last_run>\n{_format_run(s['last_run'])}\n</last_run>\n"
        "</workspace>"
    )


def _run_tool(sid: int, question: dict, name: str, args: dict) -> str:
    s = db.get_session(sid)
    if name == "advance_stage":
        db.update_session(sid, stage=args["stage"])
        return f"Stage is now {args['stage']}."
    if name == "reveal_next_part":
        nxt = s["part_index"] + 1
        if nxt >= len(question["parts"]):
            return "There are no more parts. Call end_interview when you're ready to wrap up."
        db.update_session(sid, part_index=nxt, stage="clarify")
        p = question["parts"][nxt]
        return f"Revealed part {nxt + 1} to the candidate (stage reset to clarify):\n{p['prompt']}"
    if name == "end_interview":
        db.update_session(sid, stage="done", ended_at=time.time())
        return "Interview ended. Say a brief goodbye."
    return f"Unknown tool {name}"


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


async def take_turn(sid: int, text: str | None, code: str, scratchpad: str) -> AsyncIterator[str]:
    """Add the candidate's message and stream the interviewer's reply as SSE events."""
    db.update_session(sid, code=code, scratchpad=scratchpad)
    s = db.get_session(sid)
    question = db.get_question(s["question_id"])

    chat = text if text else START_MESSAGE
    assist = db.get_transcript(sid, "assistant", after_id=s["assist_seen"])
    content = [
        {"type": "text", "text": _workspace(s, len(question["parts"]), assist)},
        {"type": "text", "text": chat},
    ]
    # The candidate's message is saved only once the API has answered it, so a
    # failed or declined turn leaves no stray message behind.
    pending = content

    system = [{"type": "text", "text": interviewer_system(question), "cache_control": {"type": "ephemeral"}}]

    while True:
        try:
            async with client.beta.messages.stream(
                model=MODEL,
                max_tokens=64000,
                betas=BETAS,
                fallbacks="default",
                thinking={"type": "adaptive"},
                output_config={"effort": "low"},
                cache_control={"type": "ephemeral"},
                system=system,
                tools=TOOLS,
                tool_choice={"type": "auto"},
                messages=db.get_api_messages(sid) + ([{"role": "user", "content": pending}] if pending else []),
            ) as stream:
                async for event in stream:
                    if event.type == "content_block_delta" and event.delta.type == "text_delta":
                        yield _sse({"type": "text", "text": event.delta.text})
                msg = await stream.get_final_message()
        except Exception as e:  # surface API errors in the chat instead of a dead stream
            yield _sse({"type": "error", "message": f"{type(e).__name__}: {e}"})
            return

        if msg.stop_reason == "refusal":
            yield _sse({"type": "discard"})
            yield _sse({"type": "error", "message": "The interviewer declined to respond to that message."})
            break

        if pending:
            db.add_message(sid, "user", pending, display=text or None)
            if assist:
                db.update_session(sid, assist_seen=assist[-1]["id"])
            pending = None
        # Store the full content (thinking blocks included) so history stays append-only.
        reply = "".join(b.text for b in msg.content if b.type == "text")
        db.add_message(sid, "assistant", [b.to_dict(mode="json") for b in msg.content], display=reply or None)
        yield _sse({"type": "message_end"})

        if msg.stop_reason != "tool_use":
            break

        results = []
        for block in msg.content:
            if block.type == "tool_use":
                out = _run_tool(sid, question, block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": out})
        db.add_message(sid, "user", results)
        yield _sse({"type": "state", "state": session_state(sid)})

    yield _sse({"type": "done", "state": session_state(sid)})


async def generate_feedback(sid: int) -> dict:
    s = db.get_session(sid)
    q = db.get_question(s["question_id"])
    transcript = "\n\n".join(
        f"{'Candidate' if m['role'] == 'user' else 'Interviewer'}: {m['display']}" for m in db.get_transcript(sid)
    )
    minutes = int(elapsed_seconds(s) // 60)
    log = db.get_transcript(sid, "assistant")
    content = (
        f"Question: {q['title']} ({q['company']}), {len(q['parts'])} parts.\n"
        f"Candidate reached part {s['part_index'] + 1}, stage {s['stage']}, in {minutes} minutes.\n\n"
        f"<question_parts>\n{json.dumps(q['parts'], indent=2)}\n</question_parts>\n\n"
        f"<transcript>\n{transcript}\n</transcript>\n\n"
        + (f"<ai_assistant_log>\n{_assist_log(log)}\n</ai_assistant_log>\n\n" if log else "")
        + f"<final_code>\n{s['code']}\n</final_code>\n\n"
        + f"<last_run>\n{_format_run(s['last_run'])}\n</last_run>"
    )
    fb = await structured_call(FEEDBACK, [{"type": "text", "text": content}], FEEDBACK_SCHEMA)
    db.update_session(sid, feedback=fb, ended_at=s["ended_at"] or time.time())
    return fb
