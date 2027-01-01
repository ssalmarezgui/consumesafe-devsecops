"""Client GitHub REST API pour publier ou mettre à jour un commentaire consultatif."""

from __future__ import annotations

from typing import Any

import requests

from .config import ReviewerConfig

COMMENT_MARKER = "<!-- consumesafe-ai-pr-reviewer -->"


class GitHubClient:
    """Publie un commentaire unique idempotent sur une Pull Request."""

    def __init__(self, config: ReviewerConfig, session: Any | None = None) -> None:
        self.config = config
        self.session = session or requests.Session()
        self.api_base = "https://api.github.com"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def upsert_pr_comment(self, markdown_body: str) -> dict[str, Any]:
        """Crée ou met à jour le commentaire de l'agent sans jamais merger la PR."""
        if not self.config.github_ready:
            raise ValueError(
                "GITHUB_TOKEN, GITHUB_REPOSITORY et PR_NUMBER sont requis pour commenter."
            )

        body = f"{COMMENT_MARKER}\n{markdown_body}"
        comments_url = (
            f"{self.api_base}/repos/{self.config.github_repository}"
            f"/issues/{self.config.pr_number}/comments"
        )
        existing = self.session.get(comments_url, headers=self._headers(), timeout=20)
        existing.raise_for_status()

        comment_id = next(
            (item.get("id") for item in existing.json() if COMMENT_MARKER in str(item.get("body", ""))),
            None,
        )
        if comment_id is not None:
            patch_url = (
                f"{self.api_base}/repos/{self.config.github_repository}"
                f"/issues/comments/{comment_id}"
            )
            resp = self.session.patch(patch_url, headers=self._headers(), json={"body": body}, timeout=20)
        else:
            resp = self.session.post(comments_url, headers=self._headers(), json={"body": body}, timeout=20)

        resp.raise_for_status()
        return resp.json()
