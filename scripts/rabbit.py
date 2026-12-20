#!/usr/bin/env python3
"""Single-entry, sequential, fail-closed orchestrator for repository repair checks."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "scripts/doctor.py",
    "scripts/autofix.py",
    "scripts/verify.py",
    "scripts/evidence.py",
    "scripts/rabbit.py",
    ".github/workflows/repair.yml",
)


def preflight() -> int:
    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    if missing:
        print(json.dumps({"verdict": "HOLD", "missing": missing}, indent=2))
        return 1
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    if package.get("packageManager") != "pnpm@9.15.4":
        print("HOLD: unexpected package manager declaration.", file=sys.stderr)
        return 1
    print(json.dumps({"verdict": "PASS", "files": list(REQUIRED),
                      "network": "not used", "writes": "none"}, indent=2))
    return 0


def invoke(script: str, *args: str) -> int:
    result = subprocess.run([sys.executable, str(ROOT / script), *args],
                            cwd=ROOT, check=False)
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true",
                        help="Check expected files and package manager; no writes or network.")
    parser.add_argument("--doctor-only", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--fix-files", nargs="+",
                        help="Optional exact file allowlist for Prettier-only formatting.")
    parser.add_argument("--evidence-dir", default="/tmp/omega-repair-evidence")
    args = parser.parse_args()

    if args.preflight:
        return preflight()
    if args.doctor_only:
        return invoke("scripts/doctor.py")
    if args.verify_only:
        return invoke("scripts/verify.py")

    if invoke("scripts/doctor.py") != 0:
        if not args.fix_files:
            print("HOLD: diagnostics failed; no automatic fix allowlist supplied.", file=sys.stderr)
            return 1
        if invoke("scripts/autofix.py", "--files", *args.fix_files) != 0:
            print("HOLD: scoped formatter failed; stopping pipeline.", file=sys.stderr)
            return 1
        if invoke("scripts/doctor.py") != 0:
            print("HOLD: diagnostics still fail after scoped formatting.", file=sys.stderr)
            return 1

    if invoke("scripts/verify.py") != 0:
        print("HOLD: verification failed; evidence will not be sealed.", file=sys.stderr)
        return 1
    if invoke("scripts/evidence.py", "--output", args.evidence_dir) != 0:
        print("HOLD: evidence signing failed.", file=sys.stderr)
        return 1
    if invoke("scripts/evidence.py", "--verify", "--output", args.evidence_dir) != 0:
        print("HOLD: independent evidence verification failed.", file=sys.stderr)
        return 1

    print("PASS: diagnostics, verification, evidence sealing and independent verification completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
