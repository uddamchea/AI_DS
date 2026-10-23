import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# Tests never touch the network or the real library: set before `app` is imported.
import tempfile  # noqa: E402

os.environ["DS_KNOWLEDGE_AUTO_SYNC"] = "0"
os.environ["DS_KNOWLEDGE_DB"] = str(Path(tempfile.mkdtemp(prefix="ds_kb_")) / "index.sqlite")
SAMPLES = ROOT / "sample_data"


@pytest.fixture(scope="session", autouse=True)
def sample_files():
    if not (SAMPLES / "telco_churn.csv").exists():
        subprocess.run([sys.executable, str(SAMPLES / "make_samples.py")], check=True)


@pytest.fixture()
def make_session():
    """Factory for throwaway sessions; cleans up workers and files afterwards."""
    from app.sessions import SESSIONS_DIR, Session

    created = []

    def _make():
        s = Session(uuid.uuid4().hex[:12])
        created.append(s)
        return s

    yield _make
    for s in created:
        s.close()
        shutil.rmtree(SESSIONS_DIR / s.id, ignore_errors=True)


@pytest.fixture()
def kb(tmp_path, monkeypatch):
    """A fresh, empty IAB/ANA library for one test."""
    from app import config, knowledge

    monkeypatch.setattr(config, "KNOWLEDGE_DB", tmp_path / "kb.sqlite")
    ix = knowledge.get_index()
    yield ix
    ix.close()
    knowledge._indexes.clear()


@pytest.fixture(autouse=True)
def default_analyst_settings(monkeypatch, tmp_path_factory):
    """Tests never read the team's saved Analyst settings: each test starts from the defaults
    (a test that points config.WORKSPACE elsewhere keeps its own settings file there)."""
    from app import analyst, config

    real_ws, d = config.WORKSPACE, tmp_path_factory.mktemp("analyst")
    monkeypatch.setattr(analyst, "_path", lambda: (d if config.WORKSPACE == real_ws else config.WORKSPACE) / "analyst_settings.json")
