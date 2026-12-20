#!/usr/bin/env python3
"""Run the repository's five mandated checks without permitting package downloads."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "verify.json"
COMMANDS = (
    ("pnpm", "install", "--offline", "--frozen-lockfile"),
    ("pnpm", "lint"),
    ("pnpm", "typecheck"),
    ("pnpm", "test"),
    ("pnpm", "build"),
)
TIMEOUT_SECONDS = 3600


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
        return {
            "command": list(command),
            "status": "PASS" if completed.returncode == 0 else "FAIL",
            "exit_code": completed.returncode,
            "duration_seconds": round(time.monotonic() - started, 3),
            "output_line_count": len((completed.stdout or "").splitlines()),
            "output_saved": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "command": list(command), "status": "TIMEOUT", "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "output_saved": False,
        }
    except OSError as exc:
        return {
            "command": list(command), "status": "ERROR", "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "error_type": type(exc).__name__,
            "output_saved": False,
        }


def main() -> int:
    package_path = ROOT / "package.json"
    lock_path = ROOT / "pnpm-lock.yaml"
    if not package_path.is_file() or not lock_path.is_file():
        print("BLOCKED: package.json or pnpm-lock.yaml missing.", file=sys.stderr)
        return 2
    package = json.loads(package_path.read_text(encoding="utf-8"))
    if package.get("packageManager") != "pnpm@9.15.4":
        print("BLOCKED: repository packageManager is not pnpm@9.15.4.", file=sys.stderr)
        return 2

    results: list[dict[str, Any]] = []
    for command in COMMANDS:
        result = run(command)
        results.append(result)
        if result["status"] != "PASS":
            break

    report = {
        "schema_version": 1,
        "mode": "fail-closed-offline-verification",
        "package_manager": "pnpm@9.15.4",
        "network_policy": "pnpm offline mode; fails if dependencies are not cached",
        "results": results,
        "completed_all_checks": len(results) == len(COMMANDS),
        "verdict": "PASS" if len(results) == len(COMMANDS) and all(
            item["status"] == "PASS" for item in results
        ) else "HOLD",
    }
    temporary = REPORT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(REPORT)
    print(json.dumps({
        "verdict": report["verdict"],
        "checks_completed": len(results),
        "checks_required": len(COMMANDS),
        "report": REPORT.name,
    }, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
