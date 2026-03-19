from __future__ import annotations

import asyncio
import contextlib
import inspect
import io
import json
import sys
import traceback
from types import ModuleType
from typing import Any


def _is_jsonable(value: Any) -> bool:
    try:
        json.dumps(value, ensure_ascii=False, default=str)
        return True
    except Exception:
        return False


async def _maybe_await(val: Any) -> Any:
    if asyncio.iscoroutine(val):
        return await val
    return val


async def _run(code: str, args: Any) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()

    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        mod = ModuleType("tool")
        glb = mod.__dict__
        glb["__builtins__"] = __builtins__  # type: ignore[name-defined]

        exec(code, glb, glb)

        entry = glb.get("entrypoint")
        if entry is None or not callable(entry):
            raise RuntimeError("Tool code must define a callable `entrypoint(args)`")

        # Unpack args dict as keyword arguments so users can write
        # `def entrypoint(numbers: list[float])` rather than `def entrypoint(args)`.
        # Falls back to the legacy single-dict call if entrypoint only takes one positional param.
        sig = inspect.signature(entry)
        params = list(sig.parameters.values())
        use_kwargs = (
            isinstance(args, dict)
            and len(params) >= 1
            and not any(
                p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                for p in params
            )
            and not (len(params) == 1 and params[0].name == "args")
        )
        result = await _maybe_await(entry(**args) if use_kwargs else entry(args))

        if not _is_jsonable(result):
            result = str(result)

        return {
            "ok": True,
            "result": result,
            "stdout": stdout.getvalue(),
            "stderr": stderr.getvalue(),
            "error": None,
        }


def main() -> None:
    """
    Subprocess entry. Reads JSON from stdin:
      { "code": "...", "args": ... }
    Writes JSON to stdout:
      { ok, result, stdout, stderr, error }
    """
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw else {}
        code = payload.get("code", "")
        args = payload.get("args", None)
        out = asyncio.run(_run(code, args))
    except Exception as exc:
        out = {
            "ok": False,
            "result": None,
            "stdout": "",
            "stderr": "",
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(limit=5),
            },
        }
    sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()

