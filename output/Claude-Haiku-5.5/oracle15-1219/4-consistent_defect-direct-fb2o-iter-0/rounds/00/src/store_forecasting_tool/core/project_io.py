"""Create, load and save project files in JSON format."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_directory(directory: Path | str | None) -> Path:
    return Path(directory) if directory is not None else PROJECTS_DIR


def safe_filename(name: str) -> str:
    """Convert a project name into a filesystem-safe base name."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip(), flags=re.UNICODE)
    return cleaned.strip("_") or "project"


def project_path(name: str, directory: Path | str | None = None) -> Path:
    """Return the JSON file path used for a project name."""
    return _resolve_directory(directory) / f"{safe_filename(name)}.json"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = _resolve_directory(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = project_path(project.name, target_dir)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path, directory: Path | str | None = None) -> Project:
    """Load a project from a JSON file path or a project name in the projects directory."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    elif candidate.exists() and candidate.is_file():
        path = candidate
    else:
        path = project_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Path | str | None = None) -> list[str]:
    """List stored project names (file stems)."""
    target_dir = _resolve_directory(directory)
    if not target_dir.exists():
        return []
    return sorted(path.stem for path in target_dir.glob("*.json"))
