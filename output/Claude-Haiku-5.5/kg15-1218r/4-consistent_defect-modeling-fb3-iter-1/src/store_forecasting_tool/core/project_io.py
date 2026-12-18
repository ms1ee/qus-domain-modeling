"""Saving and loading project files in JSON format."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project

PathLike = Union[str, Path]


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return stem or "project"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def save_project(project: Project, file_path: Optional[PathLike] = None) -> Path:
    """Save a project as JSON under ``src/data/projects/`` by default.

    Returns the path of the written file.
    """
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    if file_path is None:
        path = PROJECTS_DIR / f"{_safe_stem(project.name)}.json"
    else:
        path = Path(file_path)
        if not path.is_absolute() and path.parent == Path("."):
            path = PROJECTS_DIR / path
        if path.suffix.lower() != ".json":
            path = path.with_suffix(".json")
    path.parent.mkdir(parents=True, exist_ok=True)

    project_id = str(uuid.uuid4())
    created_at = _now()
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            project_id = old.get("projectId", project_id)
            created_at = old.get("createdAt", created_at)
        except (OSError, json.JSONDecodeError):
            pass

    data = {
        "projectId": project_id,
        "name": project.name,
        "filePath": str(path),
        "createdAt": created_at,
        "lastModifiedAt": _now(),
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(file_path: PathLike) -> Project:
    """Load a project from a JSON file.

    A relative file name without a directory is looked up in ``src/data/projects/``.
    """
    path = Path(file_path)
    if not path.exists() and not path.is_absolute():
        candidate = PROJECTS_DIR / path
        if candidate.exists():
            path = candidate
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    body = data.get("project", data) if isinstance(data, dict) else {}
    return Project.from_dict(body)


def list_projects() -> List[Path]:
    """Return the JSON project files available in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
