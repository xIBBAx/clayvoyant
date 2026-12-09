"""Where each set's marks stand, read without Blender.

The clay sets (engine/clay/sets.py) are built inside Blender, but each one names its marks with plain numbers:
``marks = dict(desk=mark(-4.3, 3.55, 0, .82, table=1.525), ...)``. This reads those calls from the source itself, so the
checks that run before filming (how far a walk is) use the same positions the film will, with nothing copied by hand.
"""
from __future__ import annotations

import ast
import functools
from pathlib import Path

SETS_SOURCE = Path(__file__).parent / "engine" / "clay" / "sets.py"


def _number(node):
    try:
        return float(ast.literal_eval(node))
    except (ValueError, TypeError, SyntaxError):
        return None         # math.pi and the like: only ever used for the facing, which is not needed here


@functools.lru_cache(maxsize=1)
def marks() -> dict[str, dict[str, dict]]:
    """set name -> mark name -> {"pos": (x, y), "seat": bool}. A set whose marks cannot be read is left out."""
    tree = ast.parse(SETS_SOURCE.read_text(encoding="utf-8"))
    out: dict[str, dict[str, dict]] = {}
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or fn.name.startswith("_"):
            continue
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "marks" for t in node.targets)):
                continue
            call = node.value
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "dict"):
                continue
            found = {}
            for kw in call.keywords:
                m = kw.value
                if not (isinstance(m, ast.Call) and isinstance(m.func, ast.Name) and m.func.id == "mark" and len(m.args) >= 2):
                    continue
                x, y = _number(m.args[0]), _number(m.args[1])
                if x is None or y is None:
                    continue
                seat = len(m.args) >= 4 or any(k.arg == "seat" for k in m.keywords)
                found[kw.arg] = {"pos": (x, y), "seat": seat}
            if found:
                out[fn.name] = found
    return out
