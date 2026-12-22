import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_workflows import audit_text


class WorkflowAuditTests(unittest.TestCase):
    def rules(self, text):
        return {item["rule"] for item in audit_text(text, "fixture.yml")}

    def test_detects_id_token_write_and_pr_context(self):
        found = self.rules(
            "on:\n  pull_request:\njobs:\n  build:\n    permissions:\n"
            "      id-token: write\n"
        )
        self.assertIn("WRITE_PERMISSIONS", found)
        self.assertIn("PR_WRITE_SCOPE", found)

    def test_detects_write_all(self):
        self.assertIn("WRITE_ALL_PERMISSIONS", self.rules("permissions: write-all\n"))

    def test_detects_gcloud_app_deploy(self):
        self.assertIn("DEPLOY_MUTATION", self.rules("run: gcloud app deploy app.yaml\n"))

    def test_detects_gh_pr_edit(self):
        self.assertIn("PR_MUTATION", self.rules("run: gh pr edit 12 --title x\n"))

    def test_detects_public_cloud_run(self):
        self.assertIn(
            "PUBLIC_CLOUD_RUN",
            self.rules("run: gcloud run deploy api --allow-unauthenticated\n"),
        )

    def test_accepts_read_only_permissions_and_sha_pinned_action(self):
        found = self.rules(
            "permissions:\n  contents: read\njobs:\n  ci:\n"
            "    steps:\n      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n"
        )
        self.assertEqual(found, set())


if __name__ == "__main__":
    unittest.main()
