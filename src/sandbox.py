from __future__ import annotations

import ast
import builtins as _builtins
import contextlib
import io
import multiprocessing
import re
import traceback
import uuid
from pathlib import Path

import pandas as pd

CHART_DIR = Path(__file__).resolve().parent.parent / "data" / "charts"

_SAFE_BUILTIN_NAMES = (
    "len", "range", "min", "max", "sum", "sorted", "list", "dict", "set",
    "tuple", "enumerate", "zip", "str", "int", "float", "bool", "round",
    "abs", "print", "isinstance", "map", "filter", "all", "any", "reversed",
)
_SAFE_BUILTINS = {name: getattr(_builtins, name) for name in _SAFE_BUILTIN_NAMES}

_DUNDER = re.compile(r"^__.*__$")


def _validate(code: str) -> str | None:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"SyntaxError: {exc}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return "Blocked: import statements aren't allowed in run_python."
        if isinstance(node, ast.Attribute) and _DUNDER.match(node.attr):
            return f"Blocked: access to '{node.attr}' isn't allowed (sandbox-escape vector)."
        if (isinstance(node, ast.Attribute) and node.attr.startswith("read_")
                and isinstance(node.value, ast.Name) and node.value.id == "pd"):
            return f"Blocked: pd.{node.attr} isn't allowed — dataframes are already loaded via load_file."
    return None


def _worker(code: str, dataframes: dict[str, pd.DataFrame], chart_path: Path, queue) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    scope = {"__builtins__": _SAFE_BUILTINS, "pd": pd, "plt": plt, "np": np, **dataframes}
    stdout = io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout):
            exec(code, scope)  # noqa: S102
        chart = None
        if plt.get_fignums():
            plt.savefig(chart_path, bbox_inches="tight")
            chart = str(chart_path)
        plt.close("all")
        queue.put({"ok": True, "stdout": stdout.getvalue(), "chart": chart, "result": scope.get("result")})
    except Exception:
        queue.put({"ok": False, "error": traceback.format_exc()})


def run_code(code: str, dataframes: dict[str, pd.DataFrame], timeout: int = 15) -> dict:
    error = _validate(code)
    if error:
        return {"ok": False, "error": error}

    CHART_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = CHART_DIR / f"chart_{uuid.uuid4().hex}.png"

    queue: multiprocessing.Queue = multiprocessing.Queue()
    proc = multiprocessing.Process(target=_worker, args=(code, dataframes, chart_path, queue))
    proc.start()
    proc.join(timeout)
    if proc.is_alive():
        proc.terminate()
        proc.join()
        return {"ok": False, "error": f"Execution timed out after {timeout}s"}
    if queue.empty():
        return {"ok": False, "error": "Process crashed without a result (likely a segfault or killed by the OS)"}
    return queue.get()
