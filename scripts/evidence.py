#!/usr/bin/env python3
"""Create or verify an HMAC-authenticated SHA-256 manifest for the repair pipeline."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "scripts/doctor.py",
    "scripts/autofix.py",
    "scripts/verify.py",
    "scripts/evidence.py",
    "scripts/rabbit.py",
    ".github/workflows/repair.yml",
)


def key_bytes() -> bytes:
    raw = os.environ.get("OMEGA_EVIDENCE_HMAC_KEY")
    if not raw:
        raise ValueError("OMEGA_EVIDENCE_HMAC_KEY is not set.")
    key = raw.encode("utf-8")
    if len(key) < 32:
        raise ValueError("OMEGA_EVIDENCE_HMAC_KEY must contain at least 32 UTF-8 bytes.")
    return key


def manifest_bytes() -> bytes:
    entries = []
    for relative in FILES:
        path = ROOT / relative
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Required regular file missing or symlinked: {relative}")
        entries.append({
            "path": relative,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "size_bytes": path.stat().st_size,
        })
    payload = {
        "schema_version": 1,
        "algorithm": "HMAC-SHA256",
        "hash_algorithm": "SHA-256",
        "files": entries,
    }
    return (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/tmp/omega-repair-evidence"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()

    try:
        key = key_bytes()
        output = args.output if args.output.is_absolute() else (ROOT / args.output)
        output.mkdir(parents=True, exist_ok=True)
        manifest_path = output / "manifest.json"
        signature_path = output / "manifest.hmac"

        if args.verify:
            raw = manifest_path.read_bytes()
            supplied = signature_path.read_text(encoding="ascii").strip()
            expected = hmac.new(key, raw, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(supplied, expected):
                raise ValueError("HMAC signature mismatch.")
            payload = json.loads(raw)
            entries = payload.get("files", [])
            for item in entries:
                relative = item["path"]
                if relative not in FILES:
                    raise ValueError(f"Manifest contains an unapproved path: {relative}")
                target = ROOT / relative
                if not target.is_file() or target.is_symlink():
                    raise ValueError(f"Manifest target missing or symlinked: {relative}")
                actual = hashlib.sha256(target.read_bytes()).hexdigest()
                if not hmac.compare_digest(actual, item["sha256"]):
                    raise ValueError(f"SHA-256 mismatch: {relative}")
                if target.stat().st_size != item["size_bytes"]:
                    raise ValueError(f"Size mismatch: {relative}")
            if tuple(item["path"] for item in entries) != FILES:
                raise ValueError("Manifest file set/order does not match the fixed allowlist.")
            print("PASS: HMAC and all allowlisted SHA-256 digests verified.")
            return 0

        raw = manifest_bytes()
        signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
        manifest_path.write_bytes(raw)
        signature_path.write_text(signature + "\n", encoding="ascii")
        print(f"PASS: manifest and HMAC written to {output}")
        print(f"manifest_sha256={hashlib.sha256(raw).hexdigest()}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"HOLD: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
