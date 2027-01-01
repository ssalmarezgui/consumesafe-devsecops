"""Client LLM compatible OpenAI (OpenAI, Ollama, etc.) avec repli déterministe."""

from __future__ import annotations

import logging
from typing import Any

from .config import ReviewerConfig

logger = logging.getLogger(__name__)


class LLMClient:
    """Interroge un endpoint Chat Completions compatible OpenAI."""

    def __init__(self, config: ReviewerConfig, session: Any | None = None) -> None:
        self.config = config
        self.session = session

    def _get_session(self) -> Any:
        if self.session is None:
            import requests  # import paresseux : non requis en mode déterministe

            self.session = requests.Session()
        return self.session

    def review(self, sanitized_context: str, static_summary: str) -> tuple[str | None, str]:
        """Retourne (texte_revue_ia_ou_None, statut)."""
        if not self.config.llm_enabled:
            return None, "disabled_no_api_key"
        if not sanitized_context.strip():
            return None, "skipped_empty_diff"

        url = f"{self.config.llm_base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.llm_model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": self.config.load_system_prompt()},
                {
                    "role": "user",
                    "content": (
                        "Résumé de l'analyse statique déjà exécutée :\n"
                        f"{static_summary}\n\n"
                        "Diff filtré et nettoyé (secrets masqués) :\n"
                        f"```diff\n{sanitized_context}\n```"
                    ),
                },
            ],
        }

        try:
            response = self._get_session().post(
                url, headers=headers, json=payload, timeout=self.config.llm_timeout_seconds
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"].strip()
            return content, "ok"
        except Exception as exc:
            logger.warning("Repli sur analyse statique uniquement : erreur LLM (%s)", exc)
            return None, f"fallback_error:{type(exc).__name__}"