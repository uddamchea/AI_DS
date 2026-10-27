"""FastAPI application: REST + streaming chat endpoint, and the static front-end."""
from __future__ import annotations

import json
import re
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import agent, config, facts as facts_mod, fallback, history, knowledge
from .knowledge import updates as updates_mod
from .sessions import Session, manager

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager.purge_all()  # every server start begins with no old chats or datasets
    if config.DOMAIN == "marketing" and config.KNOWLEDGE_AUTO_SYNC:
        knowledge.start_sync(quick=True)  # background; skips pages that are still fresh
    yield
    knowledge.sync_manager.stop()
    manager.shutdown()


app = FastAPI(title="Backstory", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _session(sid: str) -> Session:
    s = manager.get(sid)
    if s is None:
        raise HTTPException(404, "Session not found")
    return s


@app.get("/")
def index():
    # Version each script/stylesheet link by file time, so browsers never reuse a stale copy after an update.
    from fastapi.responses import HTMLResponse

    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'/static/([\w.-]+\.(?:js|css))"', lambda m: f'/static/{m.group(1)}?v={int((STATIC / m.group(1)).stat().st_mtime)}"', html)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    return {
        "mode": "llm" if config.llm_enabled() else "offline",
        "domain": config.DOMAIN,
        "model": config.MODEL if config.llm_enabled() else None,
        "budget": {
            "preset": config.BUDGET,
            "session_token_budget": config.SESSION_TOKEN_BUDGET,
            "prompt_caching": config.PROMPT_CACHING,
            "offline_first": config.OFFLINE_FIRST,
        },
        "max_upload_mb": config.MAX_UPLOAD_MB,
        "extensions": sorted(config.ALLOWED_EXTENSIONS),
    }


@app.get("/api/knowledge")
def knowledge_status():
    """What the IAB/ANA library holds, and the state of any running sync."""
    return knowledge.library_status()


class SyncRequest(BaseModel):
    full: bool = False
    force: bool = False


@app.post("/api/knowledge/sync")
def knowledge_sync(req: SyncRequest | None = None):
    req = req or SyncRequest()
    started = knowledge.start_sync(quick=not req.full, force=req.force)
    return {"started": started, **knowledge.library_status()}


@app.get("/api/knowledge/search")
def knowledge_search(q: str):
    return [knowledge.passage_dict(p, q) for p in knowledge.search(q, k=6)]


@app.post("/api/sessions")
def create_session():
    s = manager.create()
    return {"session_id": s.id}


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    s = _session(sid)
    return {"session_id": s.id, "datasets": s.public_datasets(), "transcript": s.transcript,
            "usage": s.usage.to_dict(), "usage_tokens": s.usage.weighted()}


@app.delete("/api/sessions/{sid}")
@app.post("/api/sessions/{sid}/close")  # POST alias so navigator.sendBeacon can call it
def close_session(sid: str):
    """End a session and delete its data. Called when the page is closed or reloaded."""
    manager.delete(sid)
    return {"ok": True}


@app.delete("/api/sessions/{sid}/chat")
def clear_chat(sid: str):
    _session(sid).clear_chat()
    return {"ok": True}


def _safe_filename(name: str | None) -> str:
    base = re.sub(r"[^\w.\- ]", "_", Path(name or "").name).strip(" .")
    return base or "upload"


@app.delete("/api/sessions/{sid}/datasets/{name}")
def remove_dataset(sid: str, name: str):
    s = _session(sid)
    rec = next((d for d in s.datasets if d["name"] == name), None)
    if rec is None:
        raise HTTPException(404, "Unknown dataset")
    if rec.get("combined"):
        raise HTTPException(400, "The combined table is built from your files; remove one of those files instead.")
    gone = s.remove_dataset(name)
    siblings = [d["name"] for d in s.datasets if d.get("filename") == gone["filename"] and not d.get("combined")]
    _rebuild_combined(s)
    s.transcript.append({"role": "system", "kind": "upload", "dataset": name, "text": f"Removed {name} ({gone['filename']})"})
    s.save()
    return {"datasets": s.public_datasets(), "removed": name, "same_file": siblings}


@app.post("/api/sessions/{sid}/upload")
def upload(sid: str, files: list[UploadFile] = File(...), replace: str | None = None):
    """Upload files. replace=<dataset name> swaps that dataset for the upload; replace=same swaps any
    loaded file with the same file name."""
    s = _session(sid)
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    errors: list[str] = []
    loaded = 0
    for f in files:
        name = _safe_filename(f.filename)
        if Path(name).suffix.lower() not in config.ALLOWED_EXTENSIONS:
            errors.append(f"{name}: unsupported file type (use CSV, TSV, Excel, JSON or Parquet)")
            continue
        dest = s.dir / "uploads" / name
        i = 2
        while dest.exists():
            dest = s.dir / "uploads" / f"{Path(name).stem}_{i}{Path(name).suffix}"
            i += 1
        size = 0
        with open(dest, "wb") as out:
            while chunk := f.file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    break
                out.write(chunk)
        if size > limit:
            dest.unlink(missing_ok=True)
            errors.append(f"{name}: larger than {config.MAX_UPLOAD_MB} MB")
            continue
        if replace:   # only now that the new file arrived intact: drop what it replaces
            old = [d for d in s.datasets if not d.get("combined")
                   and (d["name"] == replace or (replace == "same" and d["filename"] == name))]
            for d in old:
                s.remove_dataset(d["name"])
                prev = s.dir / "uploads" / d["filename"]
                if prev != dest:
                    prev.unlink(missing_ok=True)
            if old and dest.name != name and not (s.dir / "uploads" / name).exists():
                dest = dest.rename(s.dir / "uploads" / name)   # keep the plain file name
        try:
            loaded += _ingest_and_log(s, dest)
        except Exception as e:  # noqa: BLE001 - surface any parse problem to the user
            dest.unlink(missing_ok=True)
            errors.append(f"{name}: could not be read ({e})")
    if loaded:
        _rebuild_combined(s)
    s.save()
    if not loaded and errors:
        raise HTTPException(400, "; ".join(errors))
    return {"datasets": s.public_datasets(), "errors": errors}


def _rebuild_combined(s: Session) -> None:
    """Join the uploaded files that share IDs into one 'combined' table (see links.build_model)."""
    import pandas as pd

    from . import links
    from .facts import detect_roles

    raw = [d for d in s.datasets if not d.get("combined")]
    model = None
    if len(raw) >= 2:
        frames = {d["name"]: pd.read_pickle(d["pkl"]) for d in raw}
        roles = {n: detect_roles(f) for n, f in frames.items()}
        try:
            model = links.build_model(frames, roles)
        except Exception:  # noqa: BLE001 - files stay usable one by one
            model = None
    old = next((d for d in s.datasets if d.get("combined")), None)
    if old:
        _facts_path(s, old).unlink(missing_ok=True)
    if model is None:
        s.set_combined(None, None)
        return
    frame = model.pop("frame")
    s.set_combined(frame, model)
    s.transcript.append({"role": "system", "kind": "upload", "dataset": "combined",
                         "text": f"Joined related files into `combined`: {model['text']}"})


def _ingest_and_log(s: Session, dest: Path) -> int:
    """Parse a stored file, register its tables, and note it in the transcript."""
    records = s.ingest(dest)
    for r in records:
        p = r["profile"]
        s.transcript.append(
            {
                "role": "system",
                "kind": "upload",
                "dataset": r["name"],
                "text": f"Loaded {r['name']}: {p['rows']:,} rows x {p['cols']} columns from {dest.name}",
            }
        )
    return len(records)


SAMPLES_DIR = config.ROOT / "sample_data"
SAMPLE_LABELS = {"marketing_campaigns": "marketing campaigns", "telco_churn": "customer churn",
                 "customer_survey": "customer survey (pairs with churn)", "retail_sales": "retail sales"}


@app.get("/api/samples")
def list_samples():
    return [
        {"name": k, "label": v}
        for k, v in SAMPLE_LABELS.items()
        if (SAMPLES_DIR / f"{k}.csv").exists()
    ]


@app.post("/api/sessions/{sid}/samples/{name}")
def load_sample(sid: str, name: str):
    s = _session(sid)
    src = SAMPLES_DIR / f"{name}.csv"
    if name not in SAMPLE_LABELS or not src.exists():
        raise HTTPException(404, "Unknown sample dataset")
    if any(d["filename"] == src.name for d in s.datasets):
        raise HTTPException(409, "That sample is already loaded")
    dest = s.dir / "uploads" / src.name
    shutil.copyfile(src, dest)
    try:
        _ingest_and_log(s, dest)
    except Exception as e:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not read the sample: {e}") from e
    _rebuild_combined(s)
    s.save()
    return {"datasets": s.public_datasets(), "errors": []}


class ChatRequest(BaseModel):
    message: str


@app.post("/api/sessions/{sid}/chat")
def chat(sid: str, req: ChatRequest):
    s = _session(sid)
    text = req.message.strip()
    if not text:
        raise HTTPException(400, "Message is empty")
    if not s.turn_lock.acquire(blocking=False):
        raise HTTPException(409, "Still working on the previous question")

    engine = agent.run_turn if config.llm_enabled() else fallback.run_turn

    def stream():
        events: list[dict] = []
        try:
            s.transcript.append({"role": "user", "text": text})
            for ev in engine(s, text):
                if ev["type"] != "status":  # status lines are transient
                    events.append(ev)
                yield (json.dumps(ev, default=str) + "\n").encode()
            yield b'{"type": "done"}\n'
        except Exception as e:  # noqa: BLE001
            ev = {"type": "error", "text": f"Unexpected error: {e}"}
            events.append(ev)
            yield (json.dumps(ev) + "\n").encode()
        finally:
            s.transcript.append({"role": "assistant", "events": events})
            s.save()
            s.turn_lock.release()
            try:
                _save_chat_history(s)
            except Exception:  # noqa: BLE001 - history must never break a chat
                pass

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/api/sessions/{sid}/files/{name}")
def get_file(sid: str, name: str, download: int = 0):
    s = _session(sid)
    path = s.dir / "outputs" / Path(name).name
    if not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=path.name if download else None)


# ---------------------------------------------------------------- workspace (see docs/WORKSPACE_DESIGN.md)

def _dataset(s: Session, name: str | None) -> dict:
    if not s.datasets:
        raise HTTPException(409, "No data loaded yet")
    if name:
        d = next((d for d in s.datasets if d["name"] == name), None)
        if d is None:
            raise HTTPException(404, "Unknown dataset")
        return d
    return s.datasets[-1]


def _facts_path(s: Session, d: dict) -> Path:
    return s.dir / f"facts_{re.sub(r'[^\w-]', '_', d['name'])}.json"


def _range(s: Session, name: str | None = None) -> dict:
    """The date range chosen for one dataset (each file has its own)."""
    ranges = getattr(s, "date_ranges", None) or {}
    return ranges.get(name, {}) if name else {}


def _get_facts(s: Session, name: str | None = None, roles: dict | None = None) -> dict:
    """Facts for a dataset, limited to the session's date range. Role fixes are kept across ranges."""
    import hashlib

    import pandas as pd

    d = _dataset(s, name)
    rng = _range(s, d["name"])
    tag = hashlib.sha1(json.dumps(rng, sort_keys=True).encode()).hexdigest()[:8] if rng else "all"
    p = _facts_path(s, d).with_name(_facts_path(s, d).stem + f"_{tag}.json")
    rp = _facts_path(s, d).with_name(_facts_path(s, d).stem + "_roles.json")
    if roles is not None:
        rp.write_text(json.dumps(roles), encoding="utf-8")
        for old in p.parent.glob(_facts_path(s, d).stem + "_*.json"):
            if old != rp:
                old.unlink(missing_ok=True)
    elif p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    df = pd.read_pickle(d["pkl"])
    saved = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else None
    full_roles = saved or facts_mod.detect_roles(df)
    bounds = facts_mod.date_bounds(df, full_roles)
    part = facts_mod.apply_range(df, full_roles, rng)
    if len(part) < 30:
        raise HTTPException(400, f"Only {len(part)} rows fall in the chosen date range; widen it.")
    f = facts_mod.build_facts(part, d["filename"], roles=json.loads(json.dumps(full_roles)) if saved or rng else None)
    f["meta"]["date_bounds"] = bounds
    f["meta"]["date_range"] = rng if bounds and rng else None
    f["meta"]["rows_total"] = int(len(df))
    if d.get("cleaning"):   # what the upload filled in or removed, listed under "What needs attention"
        from .cleaning import detail, summary
        f["alerts"].insert(0, {"id": "data:cleaning", "severity": "info", "kind": "data", "title": summary(d["cleaning"]),
                               "why": "Done automatically at upload.", "details": [detail(c) for c in d["cleaning"]],
                               "evidence": {}, "fact_refs": []})
    p.write_text(json.dumps(f), encoding="utf-8")
    return f


# ---------------------------------------------------------------- predictions page

class ModelRequest(BaseModel):
    dataset: str | None = None
    target: str | None = None
    positive: str | None = None
    exclude: list[str] = []


def _frame_in_range(s: Session, d: dict):
    import pandas as pd

    df = pd.read_pickle(d["pkl"])
    roles = _get_facts(s, d["name"])["meta"]["roles"]
    return facts_mod.apply_range(df, roles, _range(s, d["name"])), roles


@app.post("/api/sessions/{sid}/model")
def train_model(sid: str, req: ModelRequest):
    from . import modeling

    s = _session(sid)
    d = _dataset(s, req.dataset)
    df, roles = _frame_in_range(s, d)
    try:
        bundle, report = modeling.train(df, roles, req.target, req.positive, req.exclude)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    scores = modeling.score(bundle, df)
    ranked = df.assign(score=scores.round(4)).sort_values("score", ascending=False)
    idcol = roles.get("id") or next((c for c in df.columns if c.lower().endswith("id") and df[c].is_unique), None)
    show = [c for c in [idcol, *[x["feature"] for x in report["drivers"][:4]]] if c and c in df.columns]
    top = ranked.head(25)
    report["top_rows"] = {"columns": ["rank", *show, "chance"],
                          "rows": [[i + 1, *[str(v) for v in r[show]], float(r["score"])] for i, (_, r) in enumerate(top.iterrows())]}
    out = s.dir / "outputs" / f"predictions_{d['name']}.csv"
    ranked.assign(rank=range(1, len(ranked) + 1)).to_csv(out, index=False)
    report["download"] = f"/api/sessions/{sid}/files/{out.name}?download=1"
    report["dataset"] = d["name"]
    if not hasattr(s, "models"):
        s.models = {}
    s.models[d["name"]] = bundle
    return report


class WhatIfRequest(BaseModel):
    dataset: str | None = None
    values: dict = {}


@app.post("/api/sessions/{sid}/model/predict")
def what_if(sid: str, req: WhatIfRequest):
    from . import modeling

    s = _session(sid)
    d = _dataset(s, req.dataset)
    bundle = getattr(s, "models", {}).get(d["name"])
    if bundle is None:
        raise HTTPException(409, "Train a model first.")
    return {"probability": modeling.predict_one(bundle, req.values)}


class RangeRequest(BaseModel):
    dataset: str | None = None
    start: str | None = None   # ISO date, or a month name ("may") for month-only data
    end: str | None = None


@app.post("/api/sessions/{sid}/range")
def set_range(sid: str, req: RangeRequest):
    s = _session(sid)
    name = _dataset(s, req.dataset)["name"]
    ranges = getattr(s, "date_ranges", None) or {}
    ranges[name] = {k: v for k, v in (("from", req.start), ("to", req.end)) if v}
    s.date_ranges = {k: v for k, v in ranges.items() if v}
    return {"dataset": name, "date_range": ranges[name]}


def _dataset_ref(f: dict) -> dict:
    m = f["meta"]
    return {"name": m["dataset"], "rows": m["rows"], "hash": m["hash"], "period": m.get("period", {}).get("label")}


def _save_chat_history(s: Session) -> None:
    first = next((t["text"] for t in s.transcript if t.get("role") == "user"), None)
    if not first:
        return
    d = s.datasets[-1] if s.datasets else None
    ds = {"name": d["filename"], "rows": d["profile"]["rows"]} if d else {}   # no facts build here: keep chat fast
    import uuid
    item_id = getattr(s, "history_id", None) or uuid.uuid4().hex[:12]
    transcript = history.keep_files(item_id, s.transcript, s.id, s.dir / "outputs")   # charts outlive the session
    item = history.save("chat", first, {"transcript": transcript}, ds, item_id)
    if item:
        s.history_id = item["id"]


@app.get("/api/sessions/{sid}/links")
def get_links(sid: str):
    import pandas as pd

    from . import links

    s = _session(sid)
    raw = [d for d in s.datasets if not d.get("combined")]
    if len(raw) < 2:
        return {"datasets": [{"name": d["name"], "rows": d["profile"]["rows"], "cols": d["profile"]["cols"]} for d in raw],
                "links": [], "insights": []}
    frames = {d["name"]: pd.read_pickle(d["pkl"]) for d in raw}
    facts = {d["name"]: _get_facts(s, d["name"]) for d in raw}
    return links.find_links(frames, facts)


# ---- Analyst settings (one saved set for every chat; see app/analyst.py) ----
@app.get("/api/analyst")
def get_analyst():
    from . import analyst
    return {"schema": analyst.SCHEMA, "values": analyst.load(), "defaults": analyst.defaults()}


@app.put("/api/analyst")
def put_analyst(values: dict):
    from . import analyst
    return {"values": analyst.save(values)}


@app.delete("/api/analyst")
def reset_analyst():
    from . import analyst
    return {"values": analyst.save({})}


@app.get("/api/sessions/{sid}/facts")
def get_facts(sid: str, dataset: str | None = None):
    return _get_facts(_session(sid), dataset)


class RolesRequest(BaseModel):
    dataset: str | None = None
    roles: dict


@app.post("/api/sessions/{sid}/facts/roles")
def set_roles(sid: str, req: RolesRequest):
    s = _session(sid)
    current = _get_facts(s, req.dataset)["meta"]["roles"]
    try:
        return _get_facts(s, req.dataset, roles={**current, **req.roles})
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Could not rebuild with those settings: {e}") from e


class PlanRequest(BaseModel):
    dataset: str | None = None
    pool: int = 10000
    reserve_pct: float = 0.10
    alpha: float = 0.7
    max_per_customer: int = 3
    split_by: str | None = None
    include: list[str] | None = None
    save: bool = False


@app.post("/api/sessions/{sid}/plan")
def make_plan(sid: str, req: PlanRequest):
    s = _session(sid)
    f = _get_facts(s, req.dataset)
    try:
        p = facts_mod.plan(f, req.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if req.save:
        title = f"Contact plan · {p['pool']:,} contacts by {p['split_by']}"
        saved = history.save("plan", title, {"plan": dict(p), "params": req.model_dump()}, _dataset_ref(f))
        p["saved"] = {k: saved[k] for k in ("id", "kind", "title")} if saved else None
    return p


@app.get("/api/updates")
def get_updates(industry: str | None = None, source: str | None = None, topic: str | None = None):
    iid, label, _ = updates_mod.resolve(industry) if industry else (None, "", None)
    got = updates_mod.items(source, topic, industry=iid)
    pool = updates_mod.items(source, None, limit=updates_mod.MAX_ITEMS, industry=iid)   # topics from everything fetched
    return {"items": got, "topics": updates_mod.topics_from(pool, iid or "marketing"), "sources": sorted({i["source"] for i in got}),
            "industries": updates_mod.industries(), "last_fetched": updates_mod.last_fetched(industry) if industry else None,
            "time_limit": updates_mod.TIME_LIMIT}


@app.get("/api/sessions/{sid}/industry")
def detect_industry(sid: str, dataset: str | None = None):
    s = _session(sid)
    d = _dataset(s, dataset)
    p = d["profile"]
    values = [str(v[0]) for c in p["columns"] for v in (c.get("top") or [])][:400]
    names = [c["name"] for c in p["columns"]]
    if d.get("combined"):   # include the joined files' names
        names += [st["table"] for st in d["model"]["steps"]] + [d["model"]["base"]]
    return updates_mod.detect_industry(names, values, d["filename"])


class UpdatesSync(BaseModel):
    industry: str = "marketing"


@app.post("/api/updates/sync")
def sync_updates(req: UpdatesSync | None = None):
    return updates_mod.sync((req or UpdatesSync()).industry, log=lambda m: None)


@app.get("/api/history")
def list_history():
    return {"enabled": history.ENABLED, "items": history.list_items()}


@app.get("/api/history/{item_id}")
def get_history(item_id: str):
    try:
        return history.get(item_id)
    except KeyError:
        raise HTTPException(404, "Not found") from None


@app.get("/api/history/{item_id}/files/{name}")
def history_file(item_id: str, name: str, download: int = 0):
    """A chart or export kept with a saved chat."""
    try:
        d = history.files_dir(item_id)
    except KeyError:
        raise HTTPException(404, "Not found") from None
    p = d / name
    if not re.fullmatch(r"[\w.-]{1,200}", name) or not p.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(p, filename=name if download else None)


@app.delete("/api/history/{item_id}")
def delete_history(item_id: str):
    try:
        return {"deleted": history.delete(item_id)}
    except KeyError:
        raise HTTPException(404, "Not found") from None


@app.delete("/api/history")
def clear_history():
    return {"deleted": history.clear()}
