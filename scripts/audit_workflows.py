#!/usr/bin/env python3
"""Static, fail-closed audit for GitHub Actions workflow policy.

This is intentionally conservative: it reports findings for human review and
never changes GitHub, credentials, deployments, or repository state.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


WORKFLOW_ROOT = Path(__file__).resolve().parents[1] / ".github" / "workflows"

RULES = (
    (
        "WRITE_PERMISSIONS",
        re.compile(
            r"(?m)^[ \t]+(?:contents|pull-requests|issues):[ \t]*write[ \t]*$"
        ),
        "Workflow grants write permission; prefer read-only permissions and job-level escalation.",
    ),
    (
        "PUSH_MUTATION",
        re.compile(r"(?m)^[ \t]*(?:git\s+push|docker\s+push)\b"),
        "Workflow can push repository or image state.",
    ),
    (
        "PR_MUTATION",
        re.compile(r"(?m)^[ \t]*gh\s+pr\s+(?:create|merge|close)\b"),
        "Workflow can mutate pull requests.",
    ),
    (
        "DEPLOY_MUTATION",
        re.compile(r"(?m)^[ \t]*gcloud\s+(?:run\s+deploy|functions\s+deploy)\b"),
        "Workflow can deploy to Google Cloud.",
    ),
    (
        "UNSAFE_AUTOFIX",
        re.compile(r"(?i)(?:full-auto|workspace-write|--fix\b|prettier\s+.*--write)"),
        "Workflow contains an automatic write/fix mode that needs isolation and review.",
    ),
    (
        "UNPINNED_ACTION",
        re.compile(r"(?m)^[ \t]*-?[ \t]*uses:[ \t]*[^\s@]+@(?![0-9a-f]{40}\b)[^\s]+"),
        "Third-party action is referenced by tag/version instead of an immutable commit SHA.",
    ),
)


def finding(workflow: str, rule_id: str, line: int, message: str) -> dict[str, object]:
    return {
        "workflow": workflow,
        "rule": rule_id,
        "line": line,
        "message": message,
    }


def audit_file(path: Path) -> list[dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    findings: list[dict[str, object]] = []

    for rule_id, pattern, message in RULES:
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            findings.append(finding(path.name, rule_id, line, message))

    if re.search(r"(?m)^[ \t]*pull_request[ \t]*:[ \t]*$", text) and re.search(
        r"(?m)^[ \t]+(?:contents|pull-requests|issues):[ \t]*write[ \t]*$", text
    ):
        findings.append(
            finding(
                path.name,
                "PR_WRITE_SCOPE",
                1,
                "pull_request workflow has repository write permissions; untrusted PR code must not receive them.",
            )
        )

    return findings


def main() -> int:
    if not WORKFLOW_ROOT.is_dir():
        print(json.dumps({"verdict": "BLOCKED", "reason": "NO_WORKFLOW_DIRECTORY"}))
        return 1

    findings: list[dict[str, object]] = []
    files = sorted(WORKFLOW_ROOT.glob("*.y*ml"))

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
