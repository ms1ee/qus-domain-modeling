"""JSON persistence for project files under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def safe_filename(name: str) -> str:
    """Convert a project name into a filesystem-safe stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned.strip("_") or "project"


def _resolve_path(name_or_path: str, directory: Path) -> Path:
    candidate = Path(name_or_path)
    if candidate.is_file():
        return candidate
    return directory / f"{safe_filename(str(name_or_path))}.json"


def save_project(project: Project, directory: Path | None = None) -> Path:
    """Save a project as JSON and return the written path."""
    directory = Path(directory) if directory else PROJECTS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str, directory: Path | None = None) -> Project:
    """Load a project by stored name or by explicit JSON file path."""
    directory = Path(directory) if directory else PROJECTS_DIR
    path = _resolve_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    return Project.from_dict(data)


def list_projects(directory: Path | None = None) -> list[str]:
    """Return the names of stored project files."""
    directory = Path(directory) if directory else PROJECTS_DIR
    if not directory.exists():
        return []
    return sorted(path.stem for path in directory.glob("*.json"))
