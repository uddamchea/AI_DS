"""Long-lived Python worker process: one per chat session.

The parent (app/executor.py) sends one JSON request per line on stdin and reads one
JSON response per line from stdout, prefixed by SENTINEL. Variables persist between runs,
so a model trained in one step is still there in the next, like a notebook kernel.

Run as:  python -I worker.py <project_root> <session_dir>
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import linecache
import os
import sys
import time
import traceback
import warnings

SENTINEL = "\x01DSRESULT\x01"
MAX_STDOUT = 20_000


def _vm_size_mb() -> int:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmSize:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 0


def main() -> None:
    root, session_dir = sys.argv[1], sys.argv[2]
    sys.path.insert(0, root)
    os.chdir(session_dir)

    # Keep a private handle on the real stdout for the protocol; anything else that writes to
    # fd 1 (C libraries, stray prints) goes to the worker log through stderr.
    proto = os.fdopen(os.dup(1), "w", buffering=1, encoding="utf-8")
    os.dup2(2, 1)
    requests = sys.stdin
    sys.stdin = io.StringIO("")  # analysis code must never block on input()
    warnings.filterwarnings("ignore")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.figure
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import scipy.stats as stats
    import seaborn as sns
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    from app import plotstyle

    plotstyle.apply()
    plt.show = lambda *a, **k: None

    outputs = os.path.join(session_dir, "outputs")
    os.makedirs(outputs, exist_ok=True)
    results: dict = {"figures": [], "tables": [], "files": []}

    # ---- helpers exposed to analysis code -----------------------------------
    def show_table(data, title=None, max_rows=50):
        """Display a DataFrame/Series as a table in the chat."""
        if isinstance(data, pd.Series):
            data = data.to_frame()
        elif not isinstance(data, pd.DataFrame):
            data = pd.DataFrame(data)
        total = len(data)
        d = data.head(max_rows).copy()
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = [" ".join(map(str, c)).strip() for c in d.columns]
        if not isinstance(d.index, pd.RangeIndex) or d.index.name:
            unnamed = d.index.name is None
            d = d.reset_index()
            if unnamed:
                d = d.rename(columns={d.columns[0]: ""})
        payload = json.loads(d.to_json(orient="split", date_format="iso", double_precision=4))
        results["tables"].append(
            {
                "title": title,
                "columns": [str(c) for c in payload["columns"]],
                "rows": payload["data"],
                "total_rows": total,
            }
        )

    def export(obj, filename):
        """Save a DataFrame (.csv/.xlsx/.parquet) or text to a downloadable file."""
        filename = os.path.basename(str(filename))
        path = os.path.join(outputs, filename)
        ext = os.path.splitext(filename)[1].lower()
        if isinstance(obj, (pd.DataFrame, pd.Series)):
            if ext == ".xlsx":
                obj.to_excel(path)
            elif ext == ".parquet":
                pd.DataFrame(obj).to_parquet(path)
            else:
                obj.to_csv(path, index=False)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(obj))
        results["files"].append(filename)
        print(f"Saved file: {filename}")

    ns: dict = {
        "__name__": "__main__",
        "pd": pd, "np": np, "plt": plt, "sns": sns, "stats": stats, "sm": sm, "smf": smf,
        "PALETTE": plotstyle.PALETTE,
        "funnel_chart": plotstyle.funnel_chart, "funnel_by": plotstyle.funnel_by,
        "OUTPUT_DIR": outputs,
        "dfs": {},
        "show_table": show_table,
        "export": export,
    }

    def collect_figures() -> list[str]:
        names = []
        for i, num in enumerate(plt.get_fignums()):
            fig = plt.figure(num)
            try:
                plotstyle.restyle(fig)   # the chart stylist: house colors whatever the code chose
            except Exception:  # noqa: BLE001 - never lose a chart over styling
                pass
            name = f"fig_{int(time.time() * 1000)}_{i}.png"
            fig.savefig(os.path.join(outputs, name), dpi=130, bbox_inches="tight", pad_inches=0.15)
            names.append(name)
        plt.close("all")
        return names

    def render(value) -> str:
        if isinstance(value, (pd.DataFrame, pd.Series)):
            return value.to_string(max_rows=40, max_cols=20)
        return repr(value)

    def run_code(code: str) -> None:
        tree = ast.parse(code, filename="<analysis>", mode="exec")
        last = None
        if tree.body and isinstance(tree.body[-1], ast.Expr):  # notebook-style echo
            last = ast.Expression(tree.body.pop().value)
        exec(compile(tree, "<analysis>", "exec"), ns)
        if last is not None:
            value = eval(compile(last, "<analysis>", "eval"), ns)
            if value is not None and not isinstance(
                value, (matplotlib.figure.Figure, matplotlib.axes.Axes)
            ):
                print(render(value))

    def handle_run(code: str) -> dict:
        buf = io.StringIO()
        results["figures"], results["tables"], results["files"] = [], [], []
        linecache.cache["<analysis>"] = (len(code), None, code.splitlines(True), "<analysis>")
        t0, ok, err = time.time(), True, None
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                run_code(code)
        except BaseException as e:  # noqa: BLE001 - report everything, including SystemExit
            ok = False
            tb = e.__traceback__
            while tb is not None and tb.tb_frame.f_code.co_filename != "<analysis>":
                tb = tb.tb_next
            err = "".join(traceback.format_exception(type(e), e, tb)).strip()
        figures = collect_figures() if ok else []
        if not ok:
            plt.close("all")
        out = buf.getvalue()
        if len(out) > MAX_STDOUT:
            out = out[:MAX_STDOUT] + f"\n... [output truncated, {len(out) - MAX_STDOUT} more chars]"
        return {
            "ok": ok,
            "stdout": out,
            "error": err,
            "figures": figures,
            "tables": results["tables"],
            "files": results["files"],
            "duration": round(time.time() - t0, 2),
        }

    def handle_load(req: dict) -> dict:
        for d in req["datasets"]:
            frame = pd.read_pickle(d["pkl"])
            ns[d["name"]] = frame
            ns["dfs"][d["name"]] = frame
        active = req.get("active") or req["datasets"][-1]["name"]
        ns["df"] = ns["dfs"][active]
        return {"ok": True, "loaded": [d["name"] for d in req["datasets"]]}

    # Cap address space (Linux only) so a runaway analysis fails instead of freezing the laptop.
    mem_mb = int(os.environ.get("DS_EXEC_MEMORY_MB", "0") or 0)
    if mem_mb and sys.platform.startswith("linux"):
        try:
            import resource

            limit = (_vm_size_mb() + mem_mb) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        except (ValueError, OSError):
            pass

    def reply(payload: dict) -> None:
        proto.write(SENTINEL + json.dumps(payload) + "\n")
        proto.flush()

    reply({"ready": True})
    for line in requests:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            op = req.get("op", "run")
            if op == "run":
                reply(handle_run(req["code"]))
            elif op == "load":
                reply(handle_load(req))
            elif op == "ping":
                reply({"ok": True})
            else:
                reply({"ok": False, "error": f"unknown op {op}"})
        except Exception as e:  # noqa: BLE001
            reply({"ok": False, "error": f"worker error: {e}", "stdout": "", "figures": [],
                   "tables": [], "files": []})


if __name__ == "__main__":
    main()
