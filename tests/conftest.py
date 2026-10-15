import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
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
