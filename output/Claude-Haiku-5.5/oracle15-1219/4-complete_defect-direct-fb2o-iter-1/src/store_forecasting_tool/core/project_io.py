"""Create, load and save project files in JSON format."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return stem or "project"


def _resolve_directory(directory: str | Path | None) -> Path:
    return Path(directory) if directory is not None else PROJECTS_DIR


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = _resolve_directory(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project from a JSON file path, or by project name inside the projects directory."""
    candidate = Path(name_or_path)
    search_dir = _resolve_directory(directory)

    if candidate.is_file():
        path = candidate
    else:
        stem_name = candidate.stem if candidate.suffix.lower() == ".json" else str(name_or_path)
        path = search_dir / f"{_safe_stem(stem_name)}.json"
        if not path.is_file():
            raise FileNotFoundError(f"Project file not found: {name_or_path}")

    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: str | Path | None = None) -> list[str]:
    """Return the names (file stems) of all saved projects."""
    search_dir = _resolve_directory(directory)
    if not search_dir.is_dir():
        return []
    return sorted(p.stem for p in search_dir.glob("*.json"))
