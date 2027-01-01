"""Tests unitaires du moteur d'analyse statique CKS / Ingress / Secrets / Bash."""

from __future__ import annotations

import unittest

from ai_agents.pr_reviewer.diff_parser import file_to_diff
from ai_agents.pr_reviewer.static_checks import analyze_files

VULNERABLE_SAMPLE = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-vulnerable-api
spec:
  template:
    spec:
      hostNetwork: true
      containers:
        - name: api
          image: nginx:latest
          securityContext:
            privileged: true
            allowPrivilegeEscalation: true
          env:
            - name: DB_PASSWORD
              value: "super_secret_password_en_dur_123!"
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: demo-insecure-ingress
spec:
  ingressClassName: nginx
  rules:
    - host: insecure.example.com
"""

HARDENED_SAMPLE = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: safe-api
spec:
  template:
    spec:
      containers:
        - name: api
          image: ghcr.io/org/api:1.2.3
          securityContext:
            privileged: false
            allowPrivilegeEscalation: false
          resources:
            requests:
              cpu: 100m
            limits:
              cpu: 500m
"""


class TestStaticChecks(unittest.TestCase):
    def test_detects_all_vulnerable_demo_findings(self) -> None:
        diff = file_to_diff("tests/pr_reviewer/fixtures/vulnerable_ingress_demo.yaml", VULNERABLE_SAMPLE)
        findings = analyze_files([diff], full_texts={diff.path: VULNERABLE_SAMPLE})
        rules = {f.rule_id for f in findings}
        for expected in (
            "CKS-POD-001",
            "CKS-IMG-001",
            "CKS-SEC-001",
            "CKS-SEC-002",
            "SEC-ENV-001",
            "SRE-RES-001",
            "K8S-ING-001",
        ):
            self.assertIn(expected, rules, f"Règle attendue absente : {expected}")

    def test_hardened_manifest_has_no_findings(self) -> None:
        diff = file_to_diff("deploy/safe-api.yaml", HARDENED_SAMPLE)
        findings = analyze_files([diff], full_texts={diff.path: HARDENED_SAMPLE})
        self.assertEqual(findings, [])

    def test_shell_script_checks(self) -> None:
        script = "curl -fsSL https://example.com/install.sh | bash\nchmod 777 /tmp/app\n"
        diff = file_to_diff("scripts/setup.sh", script)
        rules = {f.rule_id for f in analyze_files([diff])}
        self.assertIn("SH-SEC-001", rules)
        self.assertIn("SH-SEC-002", rules)


if __name__ == "__main__":
    unittest.main()
