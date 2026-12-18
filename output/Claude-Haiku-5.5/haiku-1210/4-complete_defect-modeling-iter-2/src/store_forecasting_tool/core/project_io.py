"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .constants import PROJECTS_DIR
from .project_models import Project


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "_", name.strip())
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    """Return the default JSON file path for a project name."""
    return PROJECTS_DIR / f"{_safe_filename(name)}.json"


def list_project_files() -> List[Path]:
    """List the JSON project files available in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project to JSON and return the written file path."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat(timespec="seconds")

    project_id = uuid.uuid4().hex
    created_at = now
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
            meta = existing.get("meta", {})
            project_id = existing.get("project_id", project_id)
            created_at = meta.get("created_at", created_at)
        except (json.JSONDecodeError, OSError, AttributeError):
            pass

    payload = {
        "project_id": project_id,
        "meta": {
            "created_at": created_at,
            "last_saved_at": now,
            "file_path": str(target),
        },
        "project": project.to_dict(),
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name))
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    project_data = data.get("project", data) if isinstance(data, dict) else None
    if not isinstance(project_data, dict):
        raise ValueError(f"invalid project file: {candidate}")
    return Project.from_dict(project_data)
