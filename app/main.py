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

from . import agent, config, fallback, knowledge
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


app = FastAPI(title="AI Data Scientist", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _session(sid: str) -> Session:
    s = manager.get(sid)
    if s is None:
        raise HTTPException(404, "Session not found")
    return s


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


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


@app.post("/api/sessions/{sid}/upload")
def upload(sid: str, files: list[UploadFile] = File(...)):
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
        try:
            loaded += _ingest_and_log(s, dest)
        except Exception as e:  # noqa: BLE001 - surface any parse problem to the user
            dest.unlink(missing_ok=True)
            errors.append(f"{name}: could not be read ({e})")
    s.save()
    if not loaded and errors:
        raise HTTPException(400, "; ".join(errors))
    return {"datasets": s.public_datasets(), "errors": errors}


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
SAMPLE_LABELS = {"marketing_campaigns": "marketing campaigns", "telco_churn": "customer churn", "retail_sales": "retail sales"}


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

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/api/sessions/{sid}/files/{name}")
def get_file(sid: str, name: str, download: int = 0):
    s = _session(sid)
    path = s.dir / "outputs" / Path(name).name
    if not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=path.name if download else None)
