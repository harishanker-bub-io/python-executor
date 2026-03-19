from __future__ import annotations

import json
import os
import subprocess
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field


DEFAULT_TIMEOUT_MS = int(os.getenv("EXECUTOR_DEFAULT_TIMEOUT_MS", "8000"))
MAX_CODE_CHARS = int(os.getenv("EXECUTOR_MAX_CODE_CHARS", "8000"))


class ExecuteRequest(BaseModel):
    code: str = Field(..., description="Python source code defining entrypoint(args)")
    args: Any = Field(default=None, description="JSON-serializable args passed to entrypoint")
    timeoutMs: int | None = Field(default=None, description="Hard timeout in milliseconds")


class ExecuteError(BaseModel):
    type: str
    message: str
    traceback: str | None = None


class ExecuteResponse(BaseModel):
    ok: bool
    result: Any | None = None
    stdout: str = ""
    stderr: str = ""
    error: ExecuteError | None = None


app = FastAPI(title="python-executor", version="0.0.1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/execute", response_model=ExecuteResponse)
def execute(req: ExecuteRequest) -> ExecuteResponse:
    code = req.code or ""
    if len(code) > MAX_CODE_CHARS:
        return ExecuteResponse(
            ok=False,
            error=ExecuteError(
                type="CodeTooLarge",
                message=f"code length exceeds limit ({MAX_CODE_CHARS})",
            ),
        )

    timeout_ms = req.timeoutMs if req.timeoutMs is not None else DEFAULT_TIMEOUT_MS
    timeout_s = max(0.1, float(timeout_ms) / 1000.0)

    payload = {"code": code, "args": req.args}
    runner = os.path.join(os.path.dirname(__file__), "runner.py")

    try:
        proc = subprocess.run(
            ["python", runner],
            input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ExecuteResponse(
            ok=False,
            stdout="",
            stderr="",
            error=ExecuteError(type="Timeout", message=f"execution exceeded {timeout_ms}ms"),
        )

    # runner returns JSON on stdout; if it fails, wrap it.
    out_raw = proc.stdout.decode("utf-8", errors="replace").strip()
    if not out_raw:
        return ExecuteResponse(
            ok=False,
            stdout="",
            stderr=proc.stderr.decode("utf-8", errors="replace"),
            error=ExecuteError(type="RunnerError", message="empty runner output"),
        )

    try:
        data = json.loads(out_raw)
        return ExecuteResponse(**data)
    except Exception:
        return ExecuteResponse(
            ok=False,
            stdout="",
            stderr=proc.stderr.decode("utf-8", errors="replace"),
            error=ExecuteError(type="RunnerError", message="failed to parse runner output"),
        )

