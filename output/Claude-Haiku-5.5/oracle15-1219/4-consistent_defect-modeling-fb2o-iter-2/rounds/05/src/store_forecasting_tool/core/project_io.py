"""Create, load and save project files in JSON format.

Project files live under ``src/data/projects/``.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
PROJECT_SUFFIX = ".json"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return stem or "project"


def default_project_path(project_name: str) -> Path:
    """Return the default JSON path for a project name."""
    return PROJECTS_DIR / f"{_safe_file_stem(project_name)}{PROJECT_SUFFIX}"


def _read_raw(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_project(
    project: Project, file_path: Optional[Union[str, Path]] = None
) -> Path:
    """Save a project to JSON and return the written path."""
    path = Path(file_path) if file_path else default_project_path(project.name)
    path.parent.mkdir(parents=True, exist_ok=True)

    now = datetime.now().isoformat(timespec="seconds")
    created_at = now
    project_id = str(uuid.uuid4())
    if path.exists():
        try:
            existing = _read_raw(path)
            created_at = existing.get("createdAt", now)
            project_id = existing.get("id", project_id)
        except (OSError, ValueError):
            pass

    payload = {
        "id": project_id,
        "createdAt": created_at,
        "updatedAt": now,
        "filePath": str(path),
        "project": project.to_dict(),
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return path


def load_project(file_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or a project name."""
    path = Path(file_path)
    if not path.exists():
        candidate = PROJECTS_DIR / path.name
        if candidate.exists():
            path = candidate
        else:
            candidate = default_project_path(str(file_path))
            if candidate.exists():
                path = candidate
            else:
                raise FileNotFoundError(f"Project file not found: {file_path}")

    data = _read_raw(path)
    if isinstance(data, dict) and "project" in data:
        data = data["project"]
    if not isinstance(data, dict):
        raise ValueError(f"Invalid project file: {path}")
    return Project.from_dict(data)


def list_project_files() -> List[Path]:
    """Return all project JSON files under the projects directory."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob(f"*{PROJECT_SUFFIX}"))
