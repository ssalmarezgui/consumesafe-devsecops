"""Règles d'analyse statique DevSecOps (CKS, Ingress/TLS, Secrets, Bash)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .diff_parser import FileDiff

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - fallback sans PyYAML
    yaml = None

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "INFO": 3}

SECRET_VALUE_RE = re.compile(
    r"(?i)(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|private[_-]?key)"
    r"\s*[:=]\s*['\"]?([^\s'\",#]{6,})"
)
ENV_SECRET_NAME_RE = re.compile(
    r"(?i)(?:PASSWORD|PASSWD|SECRET|API_KEY|ACCESS_TOKEN|PRIVATE_KEY)"
)
IMAGE_LATEST_RE = re.compile(r"^\s*image\s*:\s*['\"]?([^\s'\"]+:latest)['\"]?")
PRIVILEGED_RE = re.compile(r"^\s*privileged\s*:\s*true\b", re.IGNORECASE)
PRIV_ESC_RE = re.compile(r"^\s*allowPrivilegeEscalation\s*:\s*true\b", re.IGNORECASE)
HOST_NET_RE = re.compile(r"^\s*hostNetwork\s*:\s*true\b", re.IGNORECASE)
HOST_PID_RE = re.compile(r"^\s*hostPID\s*:\s*true\b", re.IGNORECASE)
BASH_CURL_PIPE_RE = re.compile(r"\b(?:curl|wget)\b.*\|\s*(?:ba)?sh\b")
BASH_CHMOD_777_RE = re.compile(r"\bchmod\s+(?:-R\s+)?777\b")
PLACEHOLDER_MARKERS = ("${", "{{", "<", "changeme", "example", "redacted", "dummy", "os.getenv", "getenv(")


@dataclass(frozen=True)
class Finding:
    """Anomalie détectée par le moteur d'analyse statique."""

    rule_id: str
    severity: str
    file_path: str
    line: int
    title: str
    recommendation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "file_path": self.file_path,
            "line": self.line,
            "title": self.title,
            "recommendation": self.recommendation,
        }


def _is_placeholder(value: str) -> bool:
    low = value.lower()
    return any(marker in low for marker in PLACEHOLDER_MARKERS)


def _find_line(lines: list[tuple[int, str]], needle: str) -> int:
    for lineno, content in lines:
        if needle in content:
            return lineno
    return lines[0][0] if lines else 1


def _scan_yaml_document(
    doc: dict[str, Any], path: str, lines: list[tuple[int, str]]
) -> list[Finding]:
    findings: list[Finding] = []
    kind = str(doc.get("kind", "")).strip()
    metadata = doc.get("metadata") or {}
    name = str(metadata.get("name", "sans-nom"))
    spec = doc.get("spec") or {}

    if kind == "Ingress":
        if not spec.get("tls"):
            findings.append(Finding(
                "K8S-ING-001", "HIGH", path, _find_line(lines, "kind: Ingress"),
                f"Ingress '{name}' exposé sans section TLS",
                "Ajoutez un bloc spec.tls lié à cert-manager et forcez HTTPS.",
            ))
        annotations = metadata.get("annotations") or {}
        if "nginx.ingress.kubernetes.io/ssl-redirect" not in annotations:
            findings.append(Finding(
                "K8S-ING-002", "MEDIUM", path, _find_line(lines, "kind: Ingress"),
                f"Ingress '{name}' sans annotation ssl-redirect explicite",
                'Ajoutez `nginx.ingress.kubernetes.io/ssl-redirect: "true"`.',
            ))

    if kind in {"Deployment", "StatefulSet", "DaemonSet"}:
        pod_spec = (spec.get("template") or {}).get("spec") or {}
        for field_name, rule_id, desc in (
            ("hostNetwork", "CKS-POD-001", "isolez le trafic réseau du noeud"),
            ("hostPID", "CKS-POD-002", "empêchez l'accès aux processus de l'hôte"),
        ):
            if pod_spec.get(field_name) is True:
                findings.append(Finding(
                    rule_id, "CRITICAL", path, _find_line(lines, field_name),
                    f"{kind} '{name}' utilise {field_name}: true",
                    f"Désactivez {field_name} ({desc}).",
                ))
        for container in pod_spec.get("containers") or []:
            if not isinstance(container, dict):
                continue
            cname = str(container.get("name", "container"))
            image = str(container.get("image", ""))
            sec_ctx = container.get("securityContext") or {}
            resources = container.get("resources") or {}
            if image.endswith(":latest"):
                findings.append(Finding(
                    "CKS-IMG-001", "HIGH", path, _find_line(lines, image),
                    f"Conteneur '{cname}' avec tag mutable ':latest' ({image})",
                    "Épinglez un tag versionné immuable ou un digest sha256.",
                ))
            if sec_ctx.get("privileged") is True:
                findings.append(Finding(
                    "CKS-SEC-001", "CRITICAL", path, _find_line(lines, "privileged"),
                    f"Conteneur '{cname}' en mode privileged: true",
                    "Passez privileged à false et appliquez le moindre privilège.",
                ))
            if sec_ctx.get("allowPrivilegeEscalation") is True:
                findings.append(Finding(
                    "CKS-SEC-002", "HIGH", path, _find_line(lines, "allowPrivilegeEscalation"),
                    f"Conteneur '{cname}' autorise allowPrivilegeEscalation: true",
                    "Définissez `allowPrivilegeEscalation: false`.",
                ))
            if not (resources.get("limits") or {}):
                findings.append(Finding(
                    "SRE-RES-001", "MEDIUM", path, _find_line(lines, f"name: {cname}"),
                    f"Conteneur '{cname}' sans resources.limits (CPU/mémoire)",
                    "Définissez requests et limits CPU/mémoire pour éviter la saturation.",
                ))
            for env_item in container.get("env") or []:
                if not isinstance(env_item, dict):
                    continue
                env_name = str(env_item.get("name", ""))
                env_val = env_item.get("value")
                if env_val and ENV_SECRET_NAME_RE.search(env_name) and not _is_placeholder(str(env_val)):
                    findings.append(Finding(
                        "SEC-ENV-001", "CRITICAL", path, _find_line(lines, env_name),
                        f"Secret potentiel en dur dans la variable '{env_name}'",
                        "Utilisez valueFrom.secretKeyRef ou un Secret scellé.",
                    ))
    return findings


def _scan_lines(file_diff: FileDiff, skip_yaml_ast_rules: bool = False) -> list[Finding]:
    """Analyse ligne par ligne (compatible diffs partiels et exécution sans PyYAML)."""
    findings: list[Finding] = []
    path = file_diff.path
    low_path = path.lower()
    is_yaml = low_path.endswith((".yaml", ".yml")) and not skip_yaml_ast_rules
    is_shell = low_path.endswith((".sh", ".bash"))
    is_helm_tpl = "/templates/" in path.replace("\\", "/")

    prev_env_name = ""
    has_kind_ingress = has_tls = has_workload = has_limits = False
    ingress_line = workload_line = 1

    for item in file_diff.added_lines:
        line, lineno = item.content, item.line_number
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if is_yaml:
            if stripped == "kind: Ingress":
                has_kind_ingress, ingress_line = True, lineno
            elif stripped.startswith("tls:"):
                has_tls = True
            elif stripped in {"kind: Deployment", "kind: StatefulSet", "kind: DaemonSet"}:
                has_workload, workload_line = True, lineno
            elif stripped.startswith("limits:"):
                has_limits = True

            img_match = IMAGE_LATEST_RE.match(line)
            if img_match and not is_helm_tpl:
                findings.append(Finding(
                    "CKS-IMG-001", "HIGH", path, lineno,
                    f"Image avec tag mutable ':latest' ({img_match.group(1)})",
                    "Utilisez une version explicite ou un digest sha256.",
                ))
            for regex, rule_id, sev, msg, rec in (
                (PRIVILEGED_RE, "CKS-SEC-001", "CRITICAL", "Option 'privileged: true' détectée",
                 "Désactivez le mode privilégié dans securityContext."),
                (PRIV_ESC_RE, "CKS-SEC-002", "HIGH", "Option 'allowPrivilegeEscalation: true' détectée",
                 "Définissez `allowPrivilegeEscalation: false`."),
                (HOST_NET_RE, "CKS-POD-001", "CRITICAL", "Option 'hostNetwork: true' détectée",
                 "Désactivez hostNetwork pour préserver l'isolation réseau."),
                (HOST_PID_RE, "CKS-POD-002", "CRITICAL", "Option 'hostPID: true' détectée",
                 "Supprimez hostPID dans la spécification du Pod."),
            ):
                if regex.match(line):
                    findings.append(Finding(rule_id, sev, path, lineno, msg, rec))

            env_match = re.match(r"^\s*-\s*name\s*:\s*['\"]?([A-Za-z0-9_]+)['\"]?$", line)
            if env_match:
                prev_env_name = env_match.group(1)
            elif prev_env_name and ENV_SECRET_NAME_RE.search(prev_env_name):
                val_match = re.match(r"^\s*value\s*:\s*['\"]?([^'\"\n]+)['\"]?\s*$", line)
                if val_match and not _is_placeholder(val_match.group(1)):
                    findings.append(Finding(
                        "SEC-ENV-001", "CRITICAL", path, lineno,
                        f"Secret potentiel en dur dans '{prev_env_name}'",
                        "Stockez le secret via secretKeyRef ou SealedSecrets.",
                    ))
                prev_env_name = ""

        sec_match = SECRET_VALUE_RE.search(line)
        if sec_match and not _is_placeholder(sec_match.group(1)):
            findings.append(Finding(
                "SEC-GEN-001", "CRITICAL", path, lineno,
                "Mot de passe ou jeton potentiel écrit en dur",
                "Externalisez la valeur dans un secret GitHub ou Kubernetes.",
            ))

        if is_shell:
            if BASH_CURL_PIPE_RE.search(line):
                findings.append(Finding(
                    "SH-SEC-001", "HIGH", path, lineno,
                    "Exécution distante non vérifiée (curl/wget | sh)",
                    "Téléchargez le script, vérifiez son checksum, puis exécutez-le.",
                ))
            if BASH_CHMOD_777_RE.search(line):
                findings.append(Finding(
                    "SH-SEC-002", "MEDIUM", path, lineno,
                    "Permissions trop permissives (chmod 777)",
                    "Appliquez les droits minimaux (ex. 755 ou 700).",
                ))

    if has_kind_ingress and not has_tls and not is_helm_tpl:
        findings.append(Finding(
            "K8S-ING-001", "HIGH", path, ingress_line,
            "Ingress déclaré sans configuration TLS",
            "Ajoutez un bloc spec.tls avec cert-manager et ssl-redirect.",
        ))
    if has_workload and not has_limits and not is_helm_tpl:
        findings.append(Finding(
            "SRE-RES-001", "MEDIUM", path, workload_line,
            "Workload Kubernetes sans resources.limits explicites",
            "Ajoutez resources.requests et resources.limits CPU/mémoire.",
        ))
    return findings


def analyze_file_diff(file_diff: FileDiff, raw_yaml_text: str | None = None) -> list[Finding]:
    """Combine inspection YAML structurée (si disponible) et règles par ligne."""
    findings: list[Finding] = []
    lines = [(item.line_number, item.content) for item in file_diff.added_lines]
    yaml_parsed = False

    if raw_yaml_text and yaml is not None and file_diff.path.lower().endswith((".yaml", ".yml")):
        try:
            docs = [d for d in yaml.safe_load_all(raw_yaml_text) if isinstance(d, dict)]
            for doc in docs:
                findings.extend(_scan_yaml_document(doc, file_diff.path, lines))
            yaml_parsed = bool(docs)
        except Exception:
            yaml_parsed = False

    findings.extend(_scan_lines(file_diff, skip_yaml_ast_rules=yaml_parsed))
    unique = {(f.rule_id, f.file_path, f.line): f for f in findings}
    return sorted(unique.values(), key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.file_path, f.line))


def analyze_files(files: list[FileDiff], full_texts: dict[str, str] | None = None) -> list[Finding]:
    """Analyse une liste de FileDiff et trie toutes les anomalies par gravité."""
    texts = full_texts or {}
    all_findings: list[Finding] = []
    for item in files:
        all_findings.extend(analyze_file_diff(item, raw_yaml_text=texts.get(item.path)))
    return sorted(all_findings, key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.file_path, f.line))
