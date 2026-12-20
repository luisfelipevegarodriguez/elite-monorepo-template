#!/usr/bin/env python3
"""Apply formatting only to explicitly named, tracked files."""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DENY_PARTS = {".git", "node_modules", ".next", "dist", "build"}
DENY_NAMES = {".env", ".env.local", "pnpm-lock.yaml", "package-lock.json", "yarn.lock"}


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=ROOT, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", nargs="+", required=True,
                        help="Exact repository-relative tracked file paths to format.")
    args = parser.parse_args()

    paths: list[Path] = []
    for raw in args.files:
        candidate = Path(raw)
        if candidate.is_absolute() or ".." in candidate.parts or not candidate.parts:
            print(f"BLOCKED: unsafe path {raw!r}.", file=sys.stderr)
            return 2
        if any(part in DENY_PARTS for part in candidate.parts) or candidate.name in DENY_NAMES:
            print(f"BLOCKED: protected path {raw!r}.", file=sys.stderr)
            return 2
        resolved = (ROOT / candidate).resolve()
        if ROOT not in resolved.parents or not resolved.is_file():
            print(f"BLOCKED: path is missing or escapes repository: {raw!r}.", file=sys.stderr)
            return 2
        tracked = git("ls-files", "--error-unmatch", "--", candidate.as_posix())
        if tracked.returncode != 0:
            print(f"BLOCKED: file is not tracked: {raw!r}.", file=sys.stderr)
            return 2
        paths.append(candidate)

    if len({p.as_posix() for p in paths}) != len(paths):
        print("BLOCKED: duplicate paths supplied.", file=sys.stderr)
        return 2
    if not shutil.which("pnpm"):
        print("BLOCKED: pnpm is unavailable; no tooling will be downloaded.", file=sys.stderr)
        return 2

    originals = {p: (ROOT / p).read_bytes() for p in paths}
    backup_root = Path(tempfile.mkdtemp(prefix="rabbit-autofix-"))
    try:
        for path, data in originals.items():
            target = backup_root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        command = ["pnpm", "exec", "prettier", "--write", "--", *[p.as_posix() for p in paths]]
        result = subprocess.run(
            command, cwd=ROOT,
            env={**os.environ, "npm_config_offline": "true",
                 "COREPACK_ENABLE_NETWORK": "0", "GIT_TERMINAL_PROMPT": "0"},
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
        )
        if result.returncode != 0:
            for path, data in originals.items():
                (ROOT / path).write_bytes(data)
            print("FAIL: formatter failed; only the explicitly selected files were restored.")
            print((result.stdout or "")[-4000:])
            return result.returncode or 1

        changed = [p for p, before in originals.items() if (ROOT / p).read_bytes() != before]
        status = git("status", "--porcelain", "--untracked-files=all")
        if status.returncode != 0:
            print("HOLD: unable to inspect repository changes; no additional rollback attempted.")
            return 1
        changed_paths = set()
        for line in status.stdout.splitlines():
            entry = line[3:].strip().strip('"')
            if " -> " in entry:
                entry = entry.split(" -> ", 1)[1]
            changed_paths.add(entry)
        allowed = {p.as_posix() for p in paths}
        unexpected = sorted(changed_paths - allowed)
        if unexpected:
            print("HOLD: changes outside the explicit allowlist detected; they were not altered.")
            print("\n".join(unexpected))
            return 1

        print("PASS: formatting completed within the explicit file allowlist.")
        for path in changed:
            digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            print(f"{path.as_posix()} sha256={digest}")
        return 0
    finally:
        shutil.rmtree(backup_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
