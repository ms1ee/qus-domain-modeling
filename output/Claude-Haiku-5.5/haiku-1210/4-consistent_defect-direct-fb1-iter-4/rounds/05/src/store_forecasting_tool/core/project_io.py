"""Saving and loading project files (JSON) under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project


PROJECTS_DIR: Path = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned or "project"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path) -> Project:
    """Load a project from a JSON file path or a project name."""
    text = str(name_or_path).strip()
    candidates = [
        Path(text),
        PROJECTS_DIR / f"{_safe_filename(text)}.json",
        PROJECTS_DIR / text,
    ]
    for candidate in candidates:
        if candidate.is_file():
            with candidate.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project not found: {text}")


def list_projects(directory: Path | str | None = None) -> list[str]:
    """Return the names (file stems) of saved projects."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    if not target_dir.is_dir():
        return []
    return sorted(path.stem for path in target_dir.glob("*.json"))
