"""Parseur de diff Git unifié avec filtrage des fichiers sensibles."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .config import SENSITIVE_PATTERNS

DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class DiffLine:
    """Ligne ajoutée ou modifiée dans un hunk de diff."""

    line_number: int
    content: str


@dataclass
class FileDiff:
    """Ensemble des lignes ajoutées pour un fichier donné."""

    path: str
    added_lines: list[DiffLine] = field(default_factory=list)
    is_deleted: bool = False

    def added_text(self) -> str:
        return "\n".join(line.content for line in self.added_lines)


def is_sensitive_path(path: str) -> bool:
    """Détecte les fichiers sensibles à exclure avant analyse ou appel LLM."""
    normalized = path.replace("\\", "/").lower()
    name = PurePosixPath(normalized).name
    if any(name == p or name.endswith(p) or f"{p}." in name for p in SENSITIVE_PATTERNS):
        return True
    return "secret" in name and name.endswith((".yaml", ".yml", ".json"))


def parse_unified_diff(diff_text: str, exclude_sensitive: bool = True) -> list[FileDiff]:
    """Parse un diff Git unifié et extrait les lignes ajoutées par fichier."""
    files: list[FileDiff] = []
    current: FileDiff | None = None
    new_line_no = 0
    in_hunk = False

    for raw_line in diff_text.splitlines():
        header = DIFF_HEADER_RE.match(raw_line)
        if header:
            target_path = header.group(2)
            if exclude_sensitive and is_sensitive_path(target_path):
                current = None
                in_hunk = False
                continue
            current = FileDiff(path=target_path)
            files.append(current)
            in_hunk = False
            continue

        if current is None:
            continue
        if raw_line.startswith("deleted file mode"):
            current.is_deleted = True
            continue

        hunk = HUNK_HEADER_RE.match(raw_line)
        if hunk:
            new_line_no = int(hunk.group(1))
            in_hunk = True
            continue
        if not in_hunk:
            continue

        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            current.added_lines.append(DiffLine(line_number=new_line_no, content=raw_line[1:]))
            new_line_no += 1
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            continue
        elif raw_line.startswith("\\"):
            continue
        else:
            new_line_no += 1

    return [f for f in files if not f.is_deleted and f.added_lines]


def file_to_diff(path: str, content: str) -> FileDiff:
    """Convertit un fichier complet en objet FileDiff (mode démo / --file)."""
    lines = [
        DiffLine(line_number=idx, content=line)
        for idx, line in enumerate(content.splitlines(), start=1)
    ]
    return FileDiff(path=path, added_lines=lines)


def build_llm_context(files: list[FileDiff], max_chars: int = 18000) -> tuple[str, bool]:
    """Assemble un extrait borné des ajouts à transmettre au LLM."""
    chunks: list[str] = []
    total = 0
    truncated = False

    for item in files:
        block_lines = [f"### Fichier : {item.path}"]
        block_lines.extend(f"+{line.line_number}: {line.content}" for line in item.added_lines)
        block = "\n".join(block_lines) + "\n\n"
        if total + len(block) > max_chars:
            remaining = max_chars - total
            if remaining > 20:
                chunks.append(block[:remaining] + "\n...[tronqué]\n")
            truncated = True
            break
        chunks.append(block)
        total += len(block)

    return "".join(chunks).strip(), truncated
