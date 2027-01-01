"""Tests unitaires de l'orchestrateur reviewer.py et des clients LLM / GitHub."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from ai_agents.pr_reviewer.config import ReviewerConfig
from ai_agents.pr_reviewer.github_client import COMMENT_MARKER, GitHubClient
from ai_agents.pr_reviewer.llm_client import LLMClient
from ai_agents.pr_reviewer.reviewer import run, sanitize_text


class TestReviewer(unittest.TestCase):
    def test_sanitize_text_redacts_secret_values(self) -> None:
        raw = 'DB_PASSWORD="super_secret_value_123"\napi_key: myrealkey999'
        cleaned = sanitize_text(raw)
        self.assertNotIn("super_secret_value_123", cleaned)
        self.assertNotIn("myrealkey999", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_llm_client_falls_back_without_api_key(self) -> None:
        client = LLMClient(ReviewerConfig(llm_api_key=""))
        text, status = client.review("+kind: Ingress", "1 anomalie")
        self.assertIsNone(text)
        self.assertEqual(status, "disabled_no_api_key")

    def test_github_client_updates_existing_comment(self) -> None:
        cfg = ReviewerConfig(
            github_token="fake-token",
            github_repository="org/repo",
            pr_number=42,
        )
        session = MagicMock()
        get_resp = MagicMock()
        get_resp.json.return_value = [{"id": 7, "body": f"{COMMENT_MARKER}\nancien"}]
        patch_resp = MagicMock()
        patch_resp.json.return_value = {"id": 7, "body": "updated"}
        session.get.return_value = get_resp
        session.patch.return_value = patch_resp

        result = GitHubClient(cfg, session=session).upsert_pr_comment("nouveau rapport")
        self.assertEqual(result["id"], 7)
        session.patch.assert_called_once()
        session.post.assert_not_called()

    def test_cli_dry_run_generates_json_report(self) -> None:
        sample_yaml = "apiVersion: v1\nkind: Ingress\nmetadata:\n  name: demo\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample_path = Path(tmp) / "demo.yaml"
            report_path = Path(tmp) / "report.json"
            sample_path.write_text(sample_yaml, encoding="utf-8")

            with patch.dict(os.environ, {"LLM_API_KEY": ""}, clear=False):
                code = run([
                    "--file", str(sample_path),
                    "--dry-run", "--format", "json",
                    "--report-out", str(report_path),
                ])
            self.assertEqual(code, 0)
            payload = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["llm_status"], "disabled_no_api_key")
            self.assertTrue(payload["advisory_only"])
            self.assertEqual(payload["findings"][0]["rule_id"], "K8S-ING-001")


if __name__ == "__main__":
    unittest.main()
