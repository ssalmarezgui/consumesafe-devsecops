"""Orchestrateur CLI de l'agent IA de revue de Pull Requests (ConsumeSafe)."""

from __future__ import annotations

import argparse
import importlib
import json
import re
from collections import Counter
from pathlib import Path

from .config import ReviewerConfig
from .diff_parser import FileDiff, build_llm_context, file_to_diff, parse_unified_diff
from .github_client import GitHubClient
from .llm_client import LLMClient
from .static_checks import Finding, analyze_files

FALLBACK_SECRET_RE = re.compile(
    r"(?i)((?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|private[_-]?key)"
    r"\s*[:=]\s*['\"]?)([^\s'\",#]{4,})"
)


def sanitize_text(text: str) -> str:
    """Utilise ai_agents.security.sanitizer (Tassnim) si présent, sinon fallback regex."""
    try:
        module = importlib.import_module("ai_agents.security.sanitizer")
        for fn_name in ("sanitize_text", "redact_secrets", "sanitize"):
            fn = getattr(module, fn_name, None)
            if callable(fn):
                return str(fn(text))
    except ImportError:
        pass
    return FALLBACK_SECRET_RE.sub(r"\1[REDACTED]", text)


def format_markdown_report(
    files: list[FileDiff],
    findings: list[Finding],
    llm_review: str | None,
    llm_status: str,
    truncated: bool = False,
) -> str:
    """Construit un rapport Markdown clair et consultatif pour la PR GitHub."""
    counts = Counter(item.severity for item in findings)
    lines = [
        "## Revue DevSecOps & SRE (Agent IA — mode consultatif)",
        "",
        "> **Humain dans la boucle :** ce rapport n'effectue aucune fusion ni blocage "
        "automatique. Il sert d'aide à la revue avant validation humaine.",
        "",
        f"- **Fichiers analysés :** {len(files)}",
        f"- **Anomalies détectées :** {len(findings)} "
        f"(CRITIQUE: {counts['CRITICAL']} | ÉLEVÉ: {counts['HIGH']} | "
        f"MOYEN: {counts['MEDIUM']} | INFO: {counts['INFO']})",
        f"- **Statut revue LLM :** `{llm_status}`",
    ]
    if truncated:
        lines.append("- **Note :** diff tronqué pour respecter la limite de contexte LLM.")

    lines.extend(["", "### 1. Analyse statique déterministe (CKS / Ingress / Secrets)", ""])
    if not findings:
        lines.append("Aucune vulnérabilité évidente détectée par les règles statiques.")
    else:
        lines.append("| Sévérité | Règle | Fichier:Ligne | Constat | Recommandation |")
        lines.append("| --- | --- | --- | --- | --- |")
        for item in findings:
            lines.append(
                f"| **{item.severity}** | `{item.rule_id}` | `{item.file_path}:{item.line}` | "
                f"{item.title} | {item.recommendation} |"
            )

    lines.extend(["", "### 2. Recommandations complémentaires IA", ""])
    if llm_review:
        lines.append(llm_review)
    elif llm_status == "disabled_no_api_key":
        lines.append(
            "Clé `LLM_API_KEY` non configurée : l'agent a fonctionné en **mode déterministe** "
            "(règles statiques actives sans appel externe)."
        )
    else:
        lines.append(f"Analyse LLM indisponible (`{llm_status}`). Seul le contrôle statique s'applique.")

    return "\n".join(lines).strip() + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Agent IA consultatif de revue DevSecOps des Pull Requests."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--diff-file", help="Chemin vers un fichier diff Git unifié.")
    source.add_argument("--file", help="Chemin vers un manifeste/script unique (mode démo).")
    parser.add_argument("--dry-run", action="store_true", help="Affiche le rapport sans poster.")
    parser.add_argument("--post-comment", action="store_true", help="Publie/met à jour le commentaire PR.")
    parser.add_argument("--report-out", help="Chemin de sortie pour sauvegarder le rapport.")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    return parser


def run(argv: list[str] | None = None) -> int:
    """Point d'entrée exécutable depuis la CLI ou GitHub Actions."""
    args = _build_parser().parse_args(argv)
    config = ReviewerConfig.from_env()
    full_texts: dict[str, str] = {}

    if args.diff_file:
        files = parse_unified_diff(Path(args.diff_file).read_text(encoding="utf-8"), True)
    else:
        target = Path(args.file)
        content = target.read_text(encoding="utf-8")
        full_texts[str(target)] = content
        files = [file_to_diff(str(target), content)]

    findings = analyze_files(files, full_texts=full_texts)
    context, truncated = build_llm_context(files, max_chars=config.max_diff_chars)
    sanitized_context = sanitize_text(context)
    static_summary = sanitize_text(
        "\n".join(f"- [{f.severity}] {f.rule_id} {f.file_path}:{f.line} — {f.title}" for f in findings)
        or "Aucune anomalie statique."
    )
    llm_review, llm_status = LLMClient(config).review(sanitized_context, static_summary)

    if args.format == "json":
        output = json.dumps(
            {
                "files_analyzed": [f.path for f in files],
                "findings": [f.to_dict() for f in findings],
                "llm_status": llm_status,
                "llm_review": llm_review,
                "advisory_only": config.advisory_only,
            },
            indent=2,
            ensure_ascii=False,
        ) + "\n"
    else:
        output = format_markdown_report(files, findings, llm_review, llm_status, truncated)

    if args.report_out:
        out_path = Path(args.report_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output, encoding="utf-8")

    print(output)
    if args.post_comment and not args.dry_run:
        if config.github_ready:
            GitHubClient(config).upsert_pr_comment(output)
        else:
            print("[INFO] Publication GitHub ignorée : GITHUB_TOKEN/REPOSITORY/PR_NUMBER absents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
