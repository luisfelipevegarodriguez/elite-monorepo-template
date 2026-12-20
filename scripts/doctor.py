#!/usr/bin/env python3
"""Read-only diagnostics for the pnpm monorepo. Writes only defects.json."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "defects.json"
COMMANDS = (("lint",), ("typecheck",), ("test",), ("build",))
TIMEOUT_SECONDS = 1800


def run(command: tuple[str, ...]) -> dict[str, Any]:
    started = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env={**os.environ, "npm_config_offline": "true",
                 "COREPACK_ENABLE_NETWORK": "0", "GIT_TERMINAL_PROMPT": "0"},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
        output = completed.stdout or ""
        return {
            "command": list(command),
            "status": "PASS" if completed.returncode == 0 else "FAIL",
            "exit_code": completed.returncode,
            "duration_seconds": round(time.monotonic() - started, 3),
            "output_tail": output.splitlines()[-20:],
        }
    except subprocess.TimeoutExpired:
        return {
            "command": list(command), "status": "TIMEOUT", "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "output_tail": ["Timed out; process output omitted."],
        }
    except OSError as exc:
        return {
            "command": list(command), "status": "ERROR", "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "output_tail": [f"{type(exc).__name__}: {exc}"],
        }


def main() -> int:
    if not (ROOT / "package.json").is_file() or not (ROOT / "pnpm-lock.yaml").is_file():
        print("BLOCKED: package.json or pnpm-lock.yaml missing.", file=sys.stderr)
        return 2
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    expected = package.get("packageManager", "")
    if expected != "pnpm@9.15.4":
        print(f"BLOCKED: expected pnpm@9.15.4, found {expected!r}.", file=sys.stderr)
        return 2
    if not shutil.which("pnpm"):
        print("BLOCKED: pnpm is not installed; doctor will not download tooling.", file=sys.stderr)
        return 2

    results = [run(("pnpm", *command)) for command in COMMANDS]
    report = {
        "schema_version": 1,
        "mode": "read-only-diagnostics",
        "repository": "elite-monorepo-template",
        "package_manager": expected,
        "network_policy": "offline",
        "results": results,
        "verdict": "PASS" if all(item["status"] == "PASS" for item in results) else "HOLD",
    }
    temporary = REPORT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(REPORT)
    print(json.dumps({"verdict": report["verdict"], "report": str(REPORT.relative_to(ROOT))}, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
