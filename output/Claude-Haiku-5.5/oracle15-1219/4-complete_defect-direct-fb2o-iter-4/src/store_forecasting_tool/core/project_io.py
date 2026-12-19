"""Saving and loading project files in JSON format."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return stem or "project"


def project_file_path(name: str, directory: str | Path | None = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON under ``src/data/projects/`` and return the path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    try:
        return Project.from_dict(data)
    except TypeError as exc:
        raise ValueError(f"Project file {path} is missing required fields: {exc}") from exc


def list_projects(directory: str | Path | None = None) -> list[str]:
    """Return the sorted names (file stems) of all saved projects."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
