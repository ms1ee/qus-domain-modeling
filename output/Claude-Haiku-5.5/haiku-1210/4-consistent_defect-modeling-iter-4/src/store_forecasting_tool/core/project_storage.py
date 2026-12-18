"""JSON persistence for project files under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def project_file_for(name: str) -> Path:
    """Return the default JSON path for a project name."""
    safe = re.sub(r"[^\w\-]+", "_", name.strip()) or "project"
    return PROJECTS_DIR / f"{safe}.json"


def save_project(project: Project, file_path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project to JSON and return the written path.

    A bare file name is stored inside the projects directory.
    """
    if file_path is None:
        path = project_file_for(project.name)
    else:
        path = Path(file_path)
        if not path.is_absolute() and path.parent == Path("."):
            path = PROJECTS_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)

    created_at = _now()
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            created_at = previous.get("meta", {}).get("createdAt", created_at)
        except (json.JSONDecodeError, OSError, AttributeError):
            pass

    payload = {
        "meta": {
            "name": project.name,
            "filePath": str(path),
            "createdAt": created_at,
            "lastSavedAt": _now(),
        },
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _resolve_path(name_or_path: Union[str, Path]) -> Path:
    raw = str(name_or_path).strip()
    candidate = Path(raw)
    if candidate.exists():
        return candidate
    if candidate.suffix.lower() != ".json":
        by_name = project_file_for(raw)
        if by_name.exists():
            return by_name
    in_dir = PROJECTS_DIR / candidate.name
    if in_dir.exists():
        return in_dir
    raise FileNotFoundError(f"Project file not found: {raw}")


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name."""
    path = _resolve_path(name_or_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    project_data = data["project"] if isinstance(data, dict) and "project" in data else data
    return Project.from_dict(project_data)


def list_project_files() -> List[Path]:
    """Return all project JSON files in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
