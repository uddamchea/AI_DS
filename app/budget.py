"""Token-saving helpers: usage accounting, history collapsing, chart downscaling.

Usage is reported in "input-token equivalents" so one number tracks cost: fresh input
counts 1x, cache writes 1.25x, cache reads 0.1x and output 5x (the usual price ratios).
"""
from __future__ import annotations

import base64
import io
from dataclasses import asdict, dataclass, fields
from pathlib import Path

WEIGHTS = {"input": 1.0, "cache_write": 1.25, "cache_read": 0.1, "output": 5.0}


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cache_write: int = 0
    cache_read: int = 0
    calls: int = 0
    offline_turns: int = 0

    def add_response(self, u) -> None:
        """Add the `usage` object of one API response (missing fields count as 0)."""
        if u is None:
            return
        self.calls += 1
        self.input += getattr(u, "input_tokens", 0) or 0
        self.output += getattr(u, "output_tokens", 0) or 0
        self.cache_write += getattr(u, "cache_creation_input_tokens", 0) or 0
        self.cache_read += getattr(u, "cache_read_input_tokens", 0) or 0

    def weighted(self) -> int:
        return round(sum(getattr(self, k) * w for k, w in WEIGHTS.items()))

    def minus(self, other: "Usage") -> "Usage":
        return Usage(**{f.name: getattr(self, f.name) - getattr(other, f.name) for f in fields(self)})

    def copy(self) -> "Usage":
        return Usage(**asdict(self))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "Usage":
        d = d or {}
        return cls(**{f.name: int(d.get(f.name, 0)) for f in fields(cls)})


def usage_event(session_usage: Usage, before: Usage, budget: int, offline: bool = False) -> dict:
    turn = session_usage.minus(before)
    return {
        "type": "usage",
        "offline": offline,
        "turn_tokens": turn.weighted(),
        "turn": turn.to_dict(),
        "session_tokens": session_usage.weighted(),
        "session": session_usage.to_dict(),
        "budget": budget,
    }


def over_budget(usage: Usage, budget: int) -> bool:
    return budget > 0 and usage.weighted() >= budget


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------
def _final_text(turn: list[dict]) -> str:
    for m in reversed(turn):
        if m["role"] == "assistant":
            texts = [b.get("text", "") for b in m["content"] if b.get("type") == "text"]
            joined = "\n".join(t for t in texts if t.strip()).strip()
            if joined:
                return joined
    return ""


def collapse_old_turns(messages: list[dict], keep_turns: int) -> list[dict]:
    """Keep the last `keep_turns` turns in full; reduce older ones to question + final answer.

    A turn starts at a user message whose content is plain text. Dropping the tool calls
    inside old turns is safe: the Python session still holds their variables.
    """
    starts = [i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], str)]
    if keep_turns < 0 or len(starts) <= keep_turns:
        return messages
    cut = starts[len(starts) - keep_turns] if keep_turns else len(messages)
    out: list[dict] = list(messages[: starts[0]]) if starts else []
    bounds = starts + [len(messages)]
    for a, b in zip(starts, bounds[1:]):
        turn = messages[a:b]
        if a >= cut or len(turn) <= 2:
            out.extend(turn)
            continue
        answer = _final_text(turn) or "(analysis done)"
        note = " [Earlier analysis steps omitted to save tokens; their Python variables still exist.]"
        out.append(turn[0])
        out.append({"role": "assistant", "content": [{"type": "text", "text": answer + note}]})
    return out


# ---------------------------------------------------------------------------
# Prompt caching
# ---------------------------------------------------------------------------
CACHE = {"type": "ephemeral"}


def with_cache_breakpoint(messages: list[dict]) -> list[dict]:
    """Return a copy whose last content block carries a cache breakpoint.

    Everything before the breakpoint (tools, system prompt, earlier messages) is read from
    the cache on the next call instead of being billed as fresh input. Only the outgoing
    copy is marked; the stored history stays clean.
    """
    if not messages:
        return messages
    last = messages[-1]
    content = last["content"]
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else [dict(b) for b in content]
    if not blocks:
        return messages
    blocks[-1]["cache_control"] = CACHE
    return messages[:-1] + [{**last, "content": blocks}]


def cached_system(text: str) -> list[dict]:
    return [{"type": "text", "text": text, "cache_control": CACHE}]


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
def figure_block(path: Path, max_px: int) -> dict | None:
    """Base64 image block for the model; shrunk so it costs fewer tokens (about w*h/750)."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            im.load()
            if max_px and max(im.size) > max_px:
                im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
            if im.mode not in ("RGB", "L"):
                bg = Image.new("RGB", im.size, "white")
                bg.paste(im, mask=im.getchannel("A") if "A" in im.getbands() else None)
                im = bg
            buf = io.BytesIO()
            im.save(buf, format="PNG", optimize=True)
        data = base64.standard_b64encode(buf.getvalue()).decode()
    except Exception:  # noqa: BLE001 - never let a chart problem break the analysis
        try:
            data = base64.standard_b64encode(Path(path).read_bytes()).decode()
        except OSError:
            return None
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}
