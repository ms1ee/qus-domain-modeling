"""Create, save, load and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR: Path = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_directory(directory: Path | str | None) -> Path:
    return Path(directory) if directory is not None else PROJECTS_DIR


def project_file_path(name: str, directory: Path | str | None = None) -> Path:
    """Return the JSON path used for a project name."""
    safe_name = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    if not safe_name:
        raise ValueError("project name must not be empty")
    return _resolve_directory(directory) / f"{safe_name}.json"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Write the project as JSON and return the file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path, directory: Path | str | None = None) -> Project:
    """Load a project by file path or by project name (looked up in the projects directory)."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Path | str | None = None) -> list[str]:
    """Return the names (file stems) of all saved projects."""
    folder = _resolve_directory(directory)
    if not folder.exists():
        return []
    return sorted(path.stem for path in folder.glob("*.json"))
