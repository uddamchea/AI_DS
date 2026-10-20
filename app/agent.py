"""LLM agent: a tool-use loop that lets Claude write and run analysis code.

Flow per user message:
  1. Send conversation + dataset profiles + the `run_python` tool to the model.
  2. For every tool call, execute the code in the session's persistent Python worker and
     return stdout/tables/figures (figures are also shown to the model as images, so it can
     check its own charts).
  3. Repeat until the model answers without a tool call, or the step budget is spent.
Errors from the code go back to the model, which fixes and retries (self-repair).
"""
from __future__ import annotations

import re
from typing import Iterator

import anthropic

from . import budget, config, domain, fallback, knowledge
from .events import result_events
from .prompts import build_system_prompt, tools
from .sessions import Session

KEEP_RECENT_MESSAGES = 8  # older tool results are shortened to save context
# Questions containing these need reasoning, not a canned analysis: always use the model.
NEEDS_MODEL = re.compile(r"\b(why|explain|because|reason\w*|recommend\w*|should|suggest\w*|interpret\w*)\b", re.I)


# ---------------------------------------------------------------------------
# Tool-result formatting
# ---------------------------------------------------------------------------
def _table_text(t: dict, max_rows: int | None = None) -> str:
    max_rows = max_rows or config.TABLE_ROWS_TO_MODEL
    title = t.get("title") or "table"
    shown = min(len(t["rows"]), max_rows)
    lines = [f"[table shown to user] {title} ({t['total_rows']} rows; first {shown}):"]
    lines.append(" | ".join(t["columns"]))
    for row in t["rows"][:max_rows]:
        lines.append(" | ".join("" if v is None else str(v)[:28] for v in row))
    return "\n".join(lines)


def _result_text(res: dict, fig_numbers: list[int]) -> str:
    parts: list[str] = []
    if res.get("note"):
        parts.append(f"[note] {res['note']}")
    out = (res.get("stdout") or "").strip()
    if out:
        if len(out) > config.TOOL_OUTPUT_CHARS:
            out = out[: config.TOOL_OUTPUT_CHARS] + "\n... [stdout truncated]"
        parts.append("stdout:\n" + out)
    for t in res.get("tables", []):
        parts.append(_table_text(t))
    if fig_numbers:
        labels = ", ".join(f"Fig. {n}" for n in fig_numbers)
        parts.append(f"[{len(fig_numbers)} figure(s) shown to the user as {labels}]")
    if res.get("files"):
        parts.append("[files available for download: " + ", ".join(res["files"]) + "]")
    if not res.get("ok"):
        err = res.get("error") or "unknown error"
        parts.append("ERROR:\n" + err[-2500:])
    return "\n\n".join(parts) or "(no output)"


def _tool_result_content(session: Session, res: dict, fig_numbers: list[int]) -> list[dict] | str:
    text = _result_text(res, fig_numbers)
    if not (config.FIGURES_PER_RESULT and res.get("figures")):
        return text
    blocks: list[dict] = [{"type": "text", "text": text}]
    for name in res["figures"][: config.FIGURES_PER_RESULT]:
        block = budget.figure_block(session.dir / "outputs" / name, config.FIGURE_MAX_PX)
        if block:
            blocks.append(block)
    return blocks


# ---------------------------------------------------------------------------
# History hygiene
# ---------------------------------------------------------------------------
def _strip_images(messages: list[dict]) -> list[dict]:
    """Replace base64 images with a short note before the history is stored."""
    for m in messages:
        if m["role"] != "user" or not isinstance(m["content"], list):
            continue
        for block in m["content"]:
            if block.get("type") == "tool_result" and isinstance(block.get("content"), list):
                block["content"] = [
                    {"type": "text", "text": "[chart image omitted from history]"}
                    if b.get("type") == "image" else b
                    for b in block["content"]
                ]
    return messages


def _compact_history(messages: list[dict]) -> list[dict]:
    """Shorten old tool results so long sessions do not blow up the context window."""
    for m in messages[:-KEEP_RECENT_MESSAGES]:
        if m["role"] != "user" or not isinstance(m["content"], list):
            continue
        for block in m["content"]:
            if block.get("type") != "tool_result":
                continue
            content = block.get("content")
            if isinstance(content, str) and len(content) > 600:
                block["content"] = content[:600] + "\n... [older output shortened]"
            elif isinstance(content, list):
                for b in content:
                    if b.get("type") == "text" and len(b["text"]) > 600:
                        b["text"] = b["text"][:600] + "\n... [older output shortened]"
    return messages


def _friendly_api_error(e: Exception) -> str:
    if isinstance(e, anthropic.AuthenticationError):
        return "The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in your .env file."
    if isinstance(e, anthropic.RateLimitError):
        return "The Anthropic API rate limit was hit. Wait a moment and try again."
    if isinstance(e, anthropic.APIConnectionError):
        return "Could not reach the Anthropic API. Check your internet connection."
    if isinstance(e, anthropic.NotFoundError):
        return f"The model '{config.MODEL}' was not found. Set ANTHROPIC_MODEL in .env to a model you can use."
    if isinstance(e, anthropic.APIStatusError):
        return f"The model API returned an error ({e.status_code}): {e.message}"
    return f"Unexpected error while calling the model: {e}"


def _sources_event(query: str, passages, auto: bool) -> dict:
    return {
        "type": "sources",
        "query": query,
        "auto": auto,
        "results": [knowledge.passage_dict(p, query) for p in passages],
        "library_docs": knowledge.get_index().status()["docs"],
    }


# ---------------------------------------------------------------------------
# Offline-first: answer simple, generic requests without spending any tokens
# ---------------------------------------------------------------------------
def _answerable_offline(session: Session, text: str) -> bool:
    if not (config.OFFLINE_FIRST and session.datasets):
        return False
    if len(text.split()) > config.OFFLINE_FIRST_MAX_WORDS or NEEDS_MODEL.search(text):
        return False
    if domain.is_marketing_domain() and domain.is_marketing_query(text):
        return False  # marketing questions get the source-grounded specialist
    _, _, matched = fallback.route(text, fallback._pick_dataset(session, text)["profile"])
    return matched


def run_offline(session: Session, text: str, notice: str | None = None) -> Iterator[dict]:
    """Run the built-in analysis and record it in the model's history for later questions."""
    before = session.usage.copy()
    if notice:
        yield {"type": "text", "text": notice}
    texts: list[str] = []
    for ev in fallback.run_turn(session, text):
        if ev["type"] == "text":
            texts.append(ev["text"])
        yield ev
    session.usage.offline_turns += 1
    yield {"type": "text", "text": "_Answered by the built-in analysis: no AI tokens used. "
           "Ask for more detail, or use \u201cwhy\u201d or \u201cexplain\u201d, to bring in the AI._"}
    summary = "\n".join(texts)[:1500]
    session.messages = list(session.messages) + [
        {"role": "user", "content": text},
        {"role": "assistant", "content": [{"type": "text", "text": (
            "[Built-in analysis; its charts and tables were shown to the user.] " + summary)}]},
    ]
    yield budget.usage_event(session.usage, before, config.SESSION_TOKEN_BUDGET, offline=True)


# ---------------------------------------------------------------------------
# The loop
# ---------------------------------------------------------------------------
def run_turn(session: Session, user_text: str) -> Iterator[dict]:
    limit = config.SESSION_TOKEN_BUDGET
    if budget.over_budget(session.usage, limit):
        yield from run_offline(
            session, user_text,
            notice=f"This session has used its token budget ({session.usage.weighted():,} of {limit:,}), so the "
                   "AI is paused. The built-in analysis answers instead. Start a new session, or raise "
                   "`DS_SESSION_TOKEN_BUDGET` in `.env`, to use the AI again.",
        )
        return
    if _answerable_offline(session, user_text):
        yield from run_offline(session, user_text)
        return

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    system = build_system_prompt(session.datasets, getattr(session, "date_ranges", None))
    base_history = _compact_history(budget.collapse_old_turns(list(session.messages), config.KEEP_TURNS))
    user_content, lookups = user_text, 0
    if domain.is_marketing_domain() and domain.is_marketing_query(user_text):
        # Reference the authoritative sources first, before the model sees the question.
        passages = knowledge.search(user_text)
        yield _sources_event(user_text, passages, auto=True)
        user_content = knowledge.excerpts_for_model(passages, user_text) + "\n\n" + user_text
    messages = base_history + [{"role": "user", "content": user_content}]
    turn_start = len(base_history)
    fig_no = session.figure_count()
    steps_run = 0
    before = session.usage.copy()

    try:
        for step in range(config.MAX_AGENT_STEPS + 1):
            # Last chance = step cap reached, or the session budget ran out mid-question.
            last_chance = step == config.MAX_AGENT_STEPS or (
                step > 0 and budget.over_budget(session.usage, limit))
            yield {"type": "status", "text": "Thinking…" if step == 0 else "Reviewing results…"}
            kwargs = dict(
                model=config.MODEL,
                max_tokens=config.MAX_TOKENS,
                system=budget.cached_system(system) if config.PROMPT_CACHING else system,
                messages=budget.with_cache_breakpoint(messages) if config.PROMPT_CACHING else messages,
                tools=tools(),
            )
            if last_chance:  # budget spent: force a written conclusion
                kwargs["tool_choice"] = {"type": "none"}
            resp = client.messages.create(**kwargs)
            session.usage.add_response(getattr(resp, "usage", None))

            blocks: list[dict] = []
            calls = []
            for b in resp.content:
                if b.type == "text":
                    if b.text.strip():
                        yield {"type": "text", "text": b.text}
                    blocks.append({"type": "text", "text": b.text})
                elif b.type == "tool_use":
                    blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
                    calls.append(b)
            if not blocks:
                break
            messages.append({"role": "assistant", "content": blocks})

            if resp.stop_reason == "refusal":
                yield {"type": "error", "text": "The model declined to answer this request."}
                break
            if resp.stop_reason == "max_tokens" and not calls:
                yield {"type": "text", "text": "_(The response was cut off. Ask me to continue.)_"}
            if not calls:
                break

            results = []
            for call in calls:
                if call.name == "consult_sources":
                    lookups += 1
                    query = str((call.input or {}).get("query", "")).strip()
                    if lookups > config.KNOWLEDGE_MAX_LOOKUPS:
                        content = ("Lookup limit reached for this question. Answer with what you have, and label "
                                   "anything not supported by the excerpts as general knowledge.")
                    else:
                        yield {"type": "status", "text": "Consulting IAB, ANA and OpenStax material…"}
                        found = knowledge.search(query)
                        yield _sources_event(query, found, auto=False)
                        content = knowledge.excerpts_for_model(found, query)
                    results.append({"type": "tool_result", "tool_use_id": call.id, "content": content})
                    continue
                code = str((call.input or {}).get("code", ""))
                yield {"type": "status", "text": "Running analysis…"}
                res = session.worker.run(code)
                steps_run += 1
                events, fig_no_after = result_events(session, res, code, fig_no)
                numbers = list(range(fig_no + 1, fig_no_after + 1))
                fig_no = fig_no_after
                yield from events
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": _tool_result_content(session, res, numbers),
                        "is_error": not res.get("ok"),
                    }
                )
            messages.append({"role": "user", "content": results})

        messages[turn_start]["content"] = user_text  # excerpts are re-retrieved when needed, not kept
        session.messages = _strip_images(messages)
        yield budget.usage_event(session.usage, before, limit)

    except anthropic.APIError as e:
        msg = _friendly_api_error(e)
        yield {"type": "error", "text": msg}
        _record_interrupted_turn(session, base_history, user_text, msg, steps_run)
        yield budget.usage_event(session.usage, before, limit)
    except Exception as e:  # noqa: BLE001 - never leave the turn without a history entry
        msg = _friendly_api_error(e)
        yield {"type": "error", "text": msg}
        _record_interrupted_turn(session, base_history, user_text, msg, steps_run)
        yield budget.usage_event(session.usage, before, limit)


def _record_interrupted_turn(
    session: Session, base_history: list[dict], user_text: str, reason: str, steps_run: int
) -> None:
    """Keep history valid after a failure: roll back to a clean user/assistant pair."""
    note = f"(This analysis was interrupted: {reason}"
    if steps_run:
        note += " Python variables created before the interruption may still exist."
    note += ")"
    session.messages = base_history + [
        {"role": "user", "content": user_text},
        {"role": "assistant", "content": [{"type": "text", "text": note}]},
    ]
