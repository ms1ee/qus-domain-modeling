"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str, directory: str | Path | None = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(path_or_name)
    if candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(path_or_name), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid project file (expected a JSON object): {path}")
    return Project.from_dict(data)


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List saved project JSON files."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(base.glob("*.json"))
