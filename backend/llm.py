"""Shared Claude client settings and a helper for structured (JSON) calls."""

import json

import anthropic

MODEL = "claude-opus-5-5"
# Opt in to server-side fallback: if a turn is declined, the API retries it on
# a fallback model inside the same call.
BETAS = ["server-side-fallback-2026-07-01"]

client = anthropic.AsyncAnthropic()


class LLMError(Exception):
    pass


async def structured_call(system: str, content: list, schema: dict, effort: str = "high") -> dict:
    """One request whose reply is JSON matching `schema`."""
    async with client.beta.messages.stream(
        model=MODEL,
        max_tokens=64000,
        betas=BETAS,
        fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        system=system,
        messages=[{"role": "user", "content": content}],
    ) as stream:
        msg = await stream.get_final_message()

    if msg.stop_reason == "refusal":
        raise LLMError("The model declined this request.")
    if msg.stop_reason == "max_tokens":
        raise LLMError("The response was cut off (max_tokens).")
    text = "".join(b.text for b in msg.content if b.type == "text")
    return json.loads(text)
