"""Tests unitaires du parseur de diff Git et du filtrage des fichiers sensibles."""

from __future__ import annotations

import unittest

from ai_agents.pr_reviewer.diff_parser import (
    build_llm_context,
    is_sensitive_path,
    parse_unified_diff,
)

SAMPLE_DIFF = """diff --git a/deploy/app.yaml b/deploy/app.yaml
new file mode 100644
--- /dev/null
+++ b/deploy/app.yaml
@@ -0,0 +1,4 @@
+apiVersion: apps/v1
+kind: Deployment
+metadata:
+  name: demo
diff --git a/.env.production b/.env.production
new file mode 100644
--- /dev/null
+++ b/.env.production
@@ -0,0 +1,2 @@
+DB_PASSWORD=topsecret
diff --git a/deploy/app-secret.yaml b/deploy/app-secret.yaml
new file mode 100644
--- /dev/null
+++ b/deploy/app-secret.yaml
@@ -0,0 +1,2 @@
+kind: Secret
"""


class TestDiffParser(unittest.TestCase):
    def test_is_sensitive_path(self) -> None:
        self.assertTrue(is_sensitive_path(".env"))
        self.assertTrue(is_sensitive_path("config/.env.prod"))
        self.assertTrue(is_sensitive_path("certs/server.key"))
        self.assertTrue(is_sensitive_path("deploy/db-secret.yaml"))
        self.assertFalse(is_sensitive_path("deploy/helm/mon-app/values.yaml"))

    def test_parse_unified_diff_excludes_sensitive_files(self) -> None:
        parsed = parse_unified_diff(SAMPLE_DIFF, exclude_sensitive=True)
        self.assertEqual([f.path for f in parsed], ["deploy/app.yaml"])
        self.assertEqual(len(parsed[0].added_lines), 4)
        self.assertEqual(parsed[0].added_lines[0].line_number, 1)

    def test_build_llm_context_truncates_when_limit_exceeded(self) -> None:
        parsed = parse_unified_diff(SAMPLE_DIFF, exclude_sensitive=True)
        context, truncated = build_llm_context(parsed, max_chars=50)
        self.assertTrue(truncated)
        self.assertIn("deploy/app.yaml", context)


if __name__ == "__main__":
    unittest.main()
