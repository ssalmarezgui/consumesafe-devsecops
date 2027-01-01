"""Configuration centralisée de l'agent IA de revue de Pull Requests."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PROMPT = (
    "Tu es un ingénieur DevSecOps senior spécialisé en sécurité Kubernetes (CKS) et SRE.\n"
    "Analyse le diff de Pull Request ci-dessous (les secrets ont déjà été masqués).\n"
    "Ne propose que des améliorations concrètes et actionnables en français :\n"
    "1. Risques de sécurité critiques (CKS, RBAC, secrets, Ingress/TLS, privilèges).\n"
    "2. Fiabilité SRE (sondes, resources limits/requests, HPA/PDB, timeouts).\n"
    "3. Qualité des scripts Bash et pipelines CI/CD.\n"
    "Reste concis et structuré par sévérité (CRITICAL, HIGH, MEDIUM, INFO)."
)

SENSITIVE_PATTERNS = (
    ".env",
    ".pem",
    ".key",
    ".crt",
    ".p12",
    "id_rsa",
    "kubeconfig",
)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ReviewerConfig:
    """Paramètres runtime chargés depuis les variables d'environnement."""

    github_token: str = ""
    github_repository: str = ""
    pr_number: int | None = None
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 30
    review_prompt_path: str = "ai_agents/prompts/review-prompt.txt"
    advisory_only: bool = True
    max_diff_chars: int = 18000

    @classmethod
    def from_env(cls) -> "ReviewerConfig":
        """Construit la configuration à partir de l'environnement CI ou local."""
        raw_pr = os.getenv("PR_NUMBER", "").strip()
        raw_timeout = os.getenv("LLM_TIMEOUT_SECONDS", "30").strip()
        raw_max_chars = os.getenv("MAX_DIFF_CHARS", "18000").strip()
        return cls(
            github_token=os.getenv("GITHUB_TOKEN", "").strip(),
            github_repository=os.getenv("GITHUB_REPOSITORY", "").strip(),
            pr_number=int(raw_pr) if raw_pr.isdigit() else None,
            llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
            llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
            llm_timeout_seconds=max(5, int(raw_timeout) if raw_timeout.isdigit() else 30),
            review_prompt_path=os.getenv(
                "REVIEW_PROMPT_PATH", "ai_agents/prompts/review-prompt.txt"
            ).strip(),
            advisory_only=_as_bool(os.getenv("ADVISORY_ONLY"), default=True),
            max_diff_chars=max(1000, int(raw_max_chars) if raw_max_chars.isdigit() else 18000),
        )

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def github_ready(self) -> bool:
        return bool(self.github_token and self.github_repository and self.pr_number)

    def load_system_prompt(self) -> str:
        """Charge le prompt de Tassnim s'il existe, sinon utilise le prompt intégré."""
        path = Path(self.review_prompt_path)
        if path.is_file():
            content = path.read_text(encoding="utf-8").strip()
            if content:
                return content
        return DEFAULT_PROMPT
