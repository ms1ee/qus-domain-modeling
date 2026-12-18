"""Save and load project files in JSON format."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

# core/ -> store_forecasting_tool/ -> src/
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _resolve_directory(directory) -> Path:
    return Path(directory) if directory else PROJECTS_DIR


def project_file_path(name: str, directory=None) -> Path:
    """Return the JSON file path used for a project name."""
    safe = re.sub(r"[^\w\-]+", "_", str(name).strip()) or "project"
    return _resolve_directory(directory) / f"{safe}.json"


def save_project(project: Project, directory=None) -> Path:
    """Write the project to ``<projects dir>/<name>.json``."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path, directory=None) -> Project:
    """Load a project by name (from the projects directory) or by file path."""
    candidate = Path(str(name_or_path))
    if candidate.exists() and candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory=None) -> list[str]:
    """List the names (file stems) of saved projects."""
    folder = _resolve_directory(directory)
    if not folder.exists():
        return []
    return sorted(path.stem for path in folder.glob("*.json"))
