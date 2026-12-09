# Preppy

Mock technical interviews for **multi-part** coding questions, the kind Stripe and similar companies ask, where each part builds on the last.

Import sample questions from a PDF or text file. Preppy splits each one into parts, with hidden tests and private interviewer notes. Then you run a full interview with an AI interviewer (Claude) in a LeetCode-style editor:

1. **Clarify**: ask questions and state assumptions
2. **Design**: talk through your approach and its complexity (there's a design-notes tab)
3. **Implement**: write Python in the editor and run it
4. **Test**: run the hidden tests for the part and discuss edge cases

When a part is done, the interviewer reveals the next one. At the end you get a scorecard with per-category scores, evidence from the transcript, and what to work on next.

## Setup

You'll need Python 3.11+, Node 20+, and a Claude API credential.

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)
ant auth login            # or put ANTHROPIC_API_KEY=... in .env
./dev.sh
```

Then open http://localhost:5317. The API runs on port 8765.

## How it works

| Piece | Where |
|---|---|
| Question import (PDF/text → parts, tests, notes via structured output) | `backend/ingest.py` |
| Interviewer loop: streaming chat, tools for `advance_stage` / `reveal_next_part` / `end_interview` | `backend/interviewer.py` |
| AI coding assistant (optional): a separate Claude that edits `solution.py`; the interviewer sees and grades its use | `backend/assistant.py` |
| Interviewer persona and feedback rubric | `backend/prompts.py` |
| Code runner (subprocess, 10s timeout, per-test results) | `backend/runner.py` |
| Storage (SQLite in `data/preppy.db`) | `backend/db.py` |
| UI: library, interview room (Monaco), feedback | `frontend/src` |

With every message, the interviewer sees your current code, design notes and last run output, the same way a real interviewer watches your screen.

Shortcuts in the interview room: **⌘↵** runs your code, **⌘'** runs the tests for the current part.

The model is `claude-opus-5-5`. Chat turns use low effort to keep replies quick. Imports and feedback use high effort.

## Notes

- **Code runs on your machine** in a plain subprocess with a timeout. That's fine for running your own code locally, but it is not a sandbox, so don't expose the server to a network.
- Generated tests can occasionally be wrong. You can view and edit a question's parts through `PUT /api/questions/{id}`.
- The editor (Monaco) loads from a CDN, so the interview room needs internet access, which the AI interviewer needs anyway.
