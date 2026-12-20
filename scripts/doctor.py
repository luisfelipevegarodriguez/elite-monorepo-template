#!/usr/bin/env python3
"""Read-only preflight; writes only defects.json and never runs project scripts."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "defects.json"
REQUIRED_FILES = ("package.json", "pnpm-lock.yaml", "pnpm-workspace.yaml")


def main() -> int:
    missing = [name for name in REQUIRED_FILES if not (ROOT / name).is_file()]
    if missing:
        print(json.dumps({"verdict": "HOLD", "missing": missing}, indent=2))
        return 2

    try:
        package: dict[str, Any] = json.loads(
            (ROOT / "package.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError) as exc:
        print(f"BLOCKED: package.json cannot be parsed ({type(exc).__name__}).",
              file=sys.stderr)
        return 2

    expected = package.get("packageManager")
    if expected != "pnpm@9.15.4":
        print(f"BLOCKED: expected pnpm@9.15.4, found {expected!r}.",
              file=sys.stderr)
        return 2
    pnpm = shutil.which("pnpm")
    if not pnpm:
        print("BLOCKED: pnpm is not installed; no tooling will be downloaded.",
              file=sys.stderr)
        return 2

    version = subprocess.run(
        [pnpm, "--version"], cwd=ROOT, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    actual = version.stdout.strip()
    if version.returncode != 0 or actual != "9.15.4":
        print(f"BLOCKED: pnpm version mismatch or command failure ({actual!r}).",
              file=sys.stderr)
        return 2

    report = {
        "schema_version": 1,
        "mode": "static-read-only-preflight",
        "package_manager": expected,
        "pnpm_executable": pnpm,
        "pnpm_version": actual,
        "required_files": list(REQUIRED_FILES),
        "network": "not requested by doctor",
        "project_commands_executed": [],
        "verdict": "PASS",
    }
    temporary = REPORT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(REPORT)
    print(json.dumps({"verdict": "PASS", "report": REPORT.name,
                      "project_commands_executed": 0}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
