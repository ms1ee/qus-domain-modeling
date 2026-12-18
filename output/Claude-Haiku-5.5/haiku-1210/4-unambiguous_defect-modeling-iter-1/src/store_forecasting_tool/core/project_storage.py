"""JSON persistence for project files stored under src/data/projects/."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Union

from .paths import PROJECTS_DIR
from .project_models import Project

FORMAT_VERSION = 1
PathLike = Union[str, Path]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def safe_file_stem(name: str) -> str:
    """Turn a project name into a filesystem-safe file stem."""
    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name).strip()).strip("_")
    return stem or "project"


def default_project_path(project_name: str, directory: Optional[PathLike] = None) -> Path:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{safe_file_stem(project_name)}.json"


def save_project(
    project: Project,
    file_path: Optional[PathLike] = None,
    directory: Optional[PathLike] = None,
) -> Path:
    """Save a project as JSON and return the written path."""
    path = Path(file_path) if file_path is not None else default_project_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)

    now = _utc_now_iso()
    project_id = str(uuid.uuid4())
    created_at = now
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            project_id = previous.get("projectId", project_id)
            created_at = previous.get("createdAt", created_at)
        except (json.JSONDecodeError, OSError, AttributeError):
            pass

    payload = {
        "formatVersion": FORMAT_VERSION,
        "projectId": project_id,
        "name": project.name,
        "filePath": str(path),
        "createdAt": created_at,
        "lastSavedAt": now,
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(file_path: PathLike) -> Project:
    """Load a project from a JSON project file."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid project file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Invalid project file {path}: expected a JSON object.")
    body = data.get("project", data)
    if not isinstance(body, dict):
        raise ValueError(f"Invalid project file {path}: missing project body.")
    return Project.from_dict(body)


def list_projects(directory: Optional[PathLike] = None) -> List[Path]:
    """List project JSON files in the projects directory."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(base.glob("*.json"))
