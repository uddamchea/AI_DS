"""Parent-side manager for the per-session Python worker process.

Execution happens in a separate process using the same interpreter (the uv-managed
.venv), with a wall-clock timeout, an address-space cap and a per-session working
directory. It is NOT a hardened sandbox: it protects against runaway code, not
against hostile code. See README for details.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from .config import EXEC_MEMORY_MB, EXEC_TIMEOUT_S, ROOT

WORKER_SCRIPT = Path(__file__).with_name("worker.py")
SENTINEL = "\x01DSRESULT\x01"


class _Timeout(Exception):
    pass


class _Died(Exception):
    pass


def _failure(message: str) -> dict:
    return {"ok": False, "error": message, "stdout": "", "figures": [], "tables": [], "files": []}


class PythonWorker:
    def __init__(self, session_dir: Path):
        self.dir = session_dir
        self.proc: subprocess.Popen | None = None
        self._q: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._datasets: list[dict] = []  # [{name, pkl}] replayed after a restart
        self._active: str | None = None

    # ---- lifecycle ---------------------------------------------------------
    def _alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _spawn(self) -> None:
        env = os.environ.copy()
        env.update(
            {
                "MPLBACKEND": "Agg",
                "PYTHONUNBUFFERED": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "DS_EXEC_MEMORY_MB": str(EXEC_MEMORY_MB),
                "MPLCONFIGDIR": str(self.dir / ".mpl"),
            }
        )
        self.dir.mkdir(parents=True, exist_ok=True)
        log = open(self.dir / "worker.log", "ab")
        self.proc = subprocess.Popen(
            [sys.executable, "-I", str(WORKER_SCRIPT), str(ROOT), str(self.dir)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=self.dir,
            env=env,
        )
        self._q = queue.Queue()
        threading.Thread(target=self._reader, args=(self.proc, self._q), daemon=True).start()
        try:
            self._wait(90)  # "ready" message
        except (_Timeout, _Died) as e:
            self.kill()
            raise RuntimeError(f"Python worker failed to start ({type(e).__name__}); see worker.log") from e
        if self._datasets:
            self._call({"op": "load", "datasets": self._datasets, "active": self._active}, 120)

    @staticmethod
    def _reader(proc: subprocess.Popen, q: queue.Queue) -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            if line.startswith(SENTINEL):
                try:
                    q.put(json.loads(line[len(SENTINEL):]))
                except json.JSONDecodeError:
                    pass
        q.put(None)  # EOF: process exited

    def _wait(self, timeout: float) -> dict:
        try:
            msg = self._q.get(timeout=timeout)
        except queue.Empty:
            raise _Timeout from None
        if msg is None:
            raise _Died
        return msg

    def _call(self, payload: dict, timeout: float) -> dict:
        try:
            assert self.proc and self.proc.stdin
            self.proc.stdin.write(json.dumps(payload) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            raise _Died from None
        return self._wait(timeout)

    def kill(self) -> None:
        if self.proc is not None:
            try:
                self.proc.kill()
                self.proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                pass
        self.proc = None

    # ---- public API --------------------------------------------------------
    def register(self, name: str, pkl: str) -> None:
        """Make a dataset available in the namespace (now, and after any restart)."""
        with self._lock:
            self._datasets = [d for d in self._datasets if d["name"] != name]
            self._datasets.append({"name": name, "pkl": pkl})
            self._active = name
            if self._alive():
                try:
                    self._call({"op": "load", "datasets": [{"name": name, "pkl": pkl}], "active": name}, 120)
                except (_Timeout, _Died):
                    self.kill()  # will be respawned (and reloaded) on next run

    def unregister(self, name: str) -> None:
        """Drop a dataset from the namespace; `df` falls back to the most recent remaining one."""
        with self._lock:
            self._datasets = [d for d in self._datasets if d["name"] != name]
            self._active = self._datasets[-1]["name"] if self._datasets else None
            if self._alive():
                code = (f"dfs.pop({name!r}, None)\nglobals().pop({name!r}, None)\n"
                        f"df = dfs.get({self._active!r}) if {self._active!r} else None")
                try:
                    self._call({"op": "run", "code": code}, 30)
                except (_Timeout, _Died):
                    self.kill()

    def run(self, code: str, timeout: int | None = None) -> dict:
        timeout = timeout or EXEC_TIMEOUT_S
        with self._lock:
            try:
                restarted = not self._alive()
                if restarted:
                    self._spawn()
                result = self._call({"op": "run", "code": code}, timeout)
            except _Timeout:
                self.kill()
                return _failure(
                    f"Execution timed out after {timeout}s. The Python session was restarted: "
                    "variables are reset (datasets are reloaded). Try a cheaper approach, "
                    "for example sampling the data or a simpler model."
                )
            except _Died:
                self.kill()
                return _failure(
                    "The Python worker crashed, most likely out of memory. The session was "
                    "reset (datasets are reloaded). Try working on a sample or fewer columns."
                )
            except RuntimeError as e:
                return _failure(str(e))
            if restarted and self._datasets and len(self._datasets) > 0 and result.get("ok") is not None:
                result["note"] = "Python session (re)started; variables from earlier steps may be gone."
            return result
