"""Saving and loading project files in JSON format."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Union

from .paths import PROJECTS_DIR
from .project_models import Project
from .validation import is_safe_project_name


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def project_file_path(name: str, directory: Union[str, Path] = PROJECTS_DIR) -> Path:
    """Return the JSON file path for a project name."""
    return Path(directory) / f"{name}.json"


def save_project(project: Project, directory: Union[str, Path] = PROJECTS_DIR) -> Path:
    """Save a project as JSON and return the written file path."""
    if not is_safe_project_name(project.name):
        raise ValueError(f"Invalid project name for saving: '{project.name}'")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name, directory)

    now = _now()
    created = now
    if path.exists():
        try:
            created = json.loads(path.read_text(encoding="utf-8")).get("createdAt", now)
        except (json.JSONDecodeError, OSError):
            created = now

    payload = project.to_dict()
    payload["createdAt"] = created
    payload["updatedAt"] = now
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a saved project name."""
    text = str(path_or_name).strip()
    candidates = [Path(text), PROJECTS_DIR / text, PROJECTS_DIR / f"{text}.json"]
    for candidate in candidates:
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project file not found: {text}")


def list_saved_projects() -> list[str]:
    """Return the names of projects saved in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
