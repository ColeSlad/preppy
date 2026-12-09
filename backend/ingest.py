"""Turn an uploaded PDF or text file into structured multi-part interview questions."""

import base64

from . import db
from .llm import structured_call

SYSTEM = """You turn interview-prep material into structured, multi-part coding interview questions.

The material may contain one or many questions, written up as prompts, notes, \
transcripts or recollections. For each distinct coding question:
- Keep the original wording of each part where it exists.
- Questions in the style of Stripe (and similar companies) come in escalating parts, \
where each part extends the previous one. Preserve explicit parts. If a question \
has no explicit parts, split it into 2-4 natural escalating parts that it implies.
- The candidate codes in Python. `starter_code` is a minimal Python stub (function \
or class signatures with `pass` bodies and a short docstring) for the FIRST part \
only; give later parts an empty string unless they need a new function or class.
- `tests` are 3-8 standalone Python `assert` statements per part that exercise the \
stub's names, including edge cases. Each must run on its own after the candidate's \
code. Make sure they are correct. Later parts' tests may use earlier parts' code.
- `interviewer_notes` are private notes for the interviewer: the answers to likely \
clarifying questions, the intended approach and its time/space complexity, common \
mistakes, and good follow-up questions.
- `company` is the company the question is from if stated, else the provided \
default company, else "General".

Skip material that isn't a coding question (behavioural questions, logistics)."""

PART_SCHEMA = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string", "description": "The part's problem statement, in markdown."},
        "constraints": {"type": "string"},
        "examples": {"type": "string", "description": "Example inputs/outputs, in markdown."},
        "starter_code": {"type": "string"},
        "tests": {"type": "array", "items": {"type": "string"}},
        "interviewer_notes": {"type": "string"},
    },
    "required": ["prompt", "constraints", "examples", "starter_code", "tests", "interviewer_notes"],
    "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "company": {"type": "string"},
                    "summary": {"type": "string", "description": "One sentence."},
                    "parts": {"type": "array", "items": PART_SCHEMA},
                },
                "required": ["title", "company", "summary", "parts"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["questions"],
    "additionalProperties": False,
}


async def import_source(filename: str, data: bytes, default_company: str | None) -> list[int]:
    """Extract questions from a file and store them. Returns the new question ids."""
    if filename.lower().endswith(".pdf"):
        source = {
            "type": "document",
            "source": {
                "type": "base64",
                "media_type": "application/pdf",
                "data": base64.standard_b64encode(data).decode(),
            },
        }
    else:
        source = {"type": "text", "text": data.decode("utf-8", errors="replace")}

    instruction = "Extract the coding interview questions from this material."
    if default_company:
        instruction += f" Default company: {default_company}."
    result = await structured_call(SYSTEM, [source, {"type": "text", "text": instruction}], SCHEMA)

    ids = []
    for q in result["questions"]:
        if not q["parts"]:
            continue
        parts = [{"index": i, **p} for i, p in enumerate(q["parts"])]
        ids.append(db.add_question(q["title"], q["company"], q["summary"], parts, filename))
    return ids
