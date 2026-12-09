"""The AI coding assistant: a separate Claude that edits the candidate's solution.py on request."""

import json
from typing import AsyncIterator

from . import db
from .interviewer import _sse, visible_parts
from .llm import BETAS, MODEL, client
from .prompts import ASSISTANT

TOOLS = [
    {
        "name": "edit_code",
        "description": "Replace one exact snippet of solution.py with new text. `old_str` must appear "
        "exactly once in the file (include surrounding lines to make it unique). Use an empty "
        "`new_str` to delete.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"old_str": {"type": "string"}, "new_str": {"type": "string"}},
            "required": ["old_str", "new_str"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_code",
        "description": "Replace the whole of solution.py. Use for a new file or a large rewrite; "
        "prefer edit_code for local changes.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
            "additionalProperties": False,
        },
    },
]


def _apply(code: str, name: str, args: dict) -> tuple[str, str, str]:
    """Run one tool on `code`. Returns (new code, tool result, note for the chat)."""
    if name == "write_code":
        return args["content"], "solution.py rewritten.", "Rewrote solution.py"
    if name == "edit_code":
        old, new = args["old_str"], args["new_str"]
        n = code.count(old) if old else 0
        if n != 1:
            why = "not found" if n == 0 else f"found {n} times"
            return code, f"Error: old_str {why} in solution.py. Nothing changed.", f"Edit failed ({why})"
        added, removed = new.count("\n") + 1 if new else 0, old.count("\n") + 1
        return code.replace(old, new), "Edit applied.", f"Edited solution.py (+{added} −{removed} lines)"
    return code, f"Unknown tool {name}", f"Unknown tool {name}"


async def take_turn(sid: int, text: str, code: str) -> AsyncIterator[str]:
    """Send the candidate's request to the assistant; stream its reply and code edits as SSE."""
    db.update_session(sid, code=code)
    s = db.get_session(sid)
    question = db.get_question(s["question_id"])

    block = f"<editor file=\"solution.py\">\n{code}\n</editor>"
    if s["part_index"] > s["assist_part"]:  # show the problem when the assistant hasn't seen this part yet
        block = f"<problem>\n{json.dumps(visible_parts(question, s['part_index']), indent=2)}\n</problem>\n" + block
    pending = [{"type": "text", "text": block}, {"type": "text", "text": text}]
    system = [{"type": "text", "text": ASSISTANT, "cache_control": {"type": "ephemeral"}}]

    while True:
        try:
            async with client.beta.messages.stream(
                model=MODEL,
                max_tokens=64000,
                betas=BETAS,
                fallbacks="default",
                thinking={"type": "adaptive"},
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},
                system=system,
                tools=TOOLS,
                tool_choice={"type": "auto"},
                messages=db.get_api_messages(sid, "assistant")
                + ([{"role": "user", "content": pending}] if pending else []),
            ) as stream:
                async for event in stream:
                    if event.type == "content_block_delta" and event.delta.type == "text_delta":
                        yield _sse({"type": "text", "text": event.delta.text})
                msg = await stream.get_final_message()
        except Exception as e:
            yield _sse({"type": "error", "message": f"{type(e).__name__}: {e}"})
            return

        if msg.stop_reason == "refusal":
            yield _sse({"type": "discard"})
            yield _sse({"type": "error", "message": "The assistant declined to respond to that message."})
            break

        if pending:
            db.add_message(sid, "user", pending, display=text, channel="assistant")
            db.update_session(sid, assist_part=s["part_index"])
            pending = None

        results, notes = [], []
        if msg.stop_reason == "tool_use":
            for b in msg.content:
                if b.type == "tool_use":
                    code, out, note = _apply(code, b.name, b.input)
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
                    notes.append(f"*✎ {note}*")
        reply = "\n\n".join(["".join(b.text for b in msg.content if b.type == "text").strip(), *notes]).strip()
        db.add_message(
            sid, "assistant", [b.to_dict(mode="json") for b in msg.content], display=reply or None, channel="assistant"
        )
        yield _sse({"type": "message_end", "display": reply})

        if not results:
            break
        db.add_message(sid, "user", results, channel="assistant")
        db.update_session(sid, code=code)
        yield _sse({"type": "code", "code": code})

    yield _sse({"type": "done"})
