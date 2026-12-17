#!/usr/bin/env python3
"""Static, fail-closed audit for GitHub Actions workflow policy.

Reports risky capabilities for human review. It never changes GitHub,
credentials, deployments, or repository state.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

WORKFLOW_ROOT = Path(__file__).resolve().parents[1] / ".github" / "workflows"

PERMISSION_SCOPES = (
    "actions|checks|contents|deployments|discussions|id-token|issues|models|"
    "packages|pages|pull-requests|repository-projects|security-events|statuses"
)
RULES = (
    (
        "WRITE_PERMISSIONS",
        re.compile(
            rf"(?mi)^[ \t]*(?:{PERMISSION_SCOPES}):[ \t]*write[ \t]*(?:#.*)?$"
        ),
        "Workflow grants a GitHub token write scope; review least privilege and trust boundaries.",
    ),
    (
        "WRITE_ALL_PERMISSIONS",
        re.compile(r"(?mi)^[ \t]*permissions:[ \t]*write-all[ \t]*(?:#.*)?$"),
        "Workflow grants all GitHub token permissions; replace with an explicit least-privilege map.",
    ),
    (
        "INLINE_WRITE_PERMISSIONS",
        re.compile(
            r"(?mi)^[ \t]*permissions:[ \t]*\{[^}\n]*(?:\bwrite\b|write-all)[^}\n]*\}"
        ),
        "Inline permissions map contains write access; review every granted scope.",
    ),
    (
        "PUSH_MUTATION",
        re.compile(r"(?mi)^[ \t]*(?:git\s+push|docker\s+push)\b"),
        "Workflow can push repository or image state.",
    ),
    (
        "PR_MUTATION",
        re.compile(r"(?mi)^[ \t]*gh\s+pr\s+(?:create|merge|close|edit|reopen)\b"),
        "Workflow can mutate pull requests.",
    ),
    (
        "DEPLOY_MUTATION",
        re.compile(
            r"(?mi)^[ \t]*gcloud\s+(?:(?:run|functions|app)\s+deploy|deploy\s+releases\s+create)\b"
        ),
        "Workflow can deploy or release Google Cloud resources.",
    ),
    (
        "PUBLIC_CLOUD_RUN",
        re.compile(r"(?i)(?:--allow-unauthenticated|--no-invoker-iam-check)"),
        "Workflow configures Cloud Run to accept unauthenticated invocations; verify explicit approval.",
    ),
    (
        "UNSAFE_AUTOFIX",
        re.compile(r"(?i)(?:full-auto|workspace-write|--fix\b|prettier\s+.*--write)"),
        "Workflow contains an automatic write/fix mode that needs isolation and review.",
    ),
    (
        "UNPINNED_ACTION",
        re.compile(
            r"(?m)^[ \t]*-?[ \t]*uses:[ \t]*[^\s@]+@(?![0-9a-f]{40}\b)[^\s]+"
        ),
        "Action or reusable workflow is referenced by a mutable tag/version instead of a full commit SHA.",
    ),
)


def finding(workflow: str, rule_id: str, line: int, message: str) -> dict[str, object]:
    return {"workflow": workflow, "rule": rule_id, "line": line, "message": message}


def audit_text(text: str, workflow: str = "<memory>") -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    for rule_id, pattern, message in RULES:
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            findings.append(finding(workflow, rule_id, line, message))

    has_pull_request = bool(
        re.search(r"(?m)^[ \t]*pull_request[ \t]*:", text)
    )
    has_write_permission = any(
        rule_id in {"WRITE_PERMISSIONS", "WRITE_ALL_PERMISSIONS", "INLINE_WRITE_PERMISSIONS"}
        for _, rule_id, _, _ in findings
    )
    if has_pull_request and has_write_permission:
        findings.append(
            finding(
                workflow,
                "PR_WRITE_SCOPE",
                1,
                "pull_request workflow has write-capable token permissions; untrusted PR code must not receive them.",
            )
        )
    return findings


def audit_file(path: Path) -> list[dict[str, object]]:
    return audit_text(path.read_text(encoding="utf-8"), path.name)


def main() -> int:
    if not WORKFLOW_ROOT.is_dir():
        print(json.dumps({"verdict": "BLOCKED", "reason": "NO_WORKFLOW_DIRECTORY"}))
        return 1

    files = sorted(WORKFLOW_ROOT.glob("*.y*ml"))
    findings: list[dict[str, object]] = []
    for path in files:
        findings.extend(audit_file(path))

    result = {
        "verdict": "PASS" if not findings else "FAIL",
        "workflow_count": len(files),
        "finding_count": len(findings),
        "findings": findings,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
