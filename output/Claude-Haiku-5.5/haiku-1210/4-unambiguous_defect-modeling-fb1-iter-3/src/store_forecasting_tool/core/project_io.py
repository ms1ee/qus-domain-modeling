"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return stem or "project"


def get_project_path(name: str) -> Path:
    """Return the default JSON path for a project name."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project to JSON and return the written file path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    target = Path(path) if path else get_project_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat(timespec="seconds")

    project_id = str(uuid.uuid4())
    created_at = now
    if target.exists():
        try:
            previous = json.loads(target.read_text(encoding="utf-8"))
            project_id = previous.get("projectId", project_id)
            created_at = previous.get("createdAt", now)
        except (json.JSONDecodeError, OSError):
            pass

    document = {
        "projectId": project_id,
        "name": project.name,
        "filePath": str(target),
        "createdAt": created_at,
        "updatedAt": now,
        "project": project.to_dict(),
    }
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by file path or by project name."""
    candidates = [Path(name_or_path), get_project_path(str(name_or_path))]
    path = next((c for c in candidates if c.is_file()), None)
    if path is None:
        raise FileNotFoundError(f"No project file found for '{name_or_path}'.")
    document = json.loads(path.read_text(encoding="utf-8"))
    payload = document.get("project", document)
    return Project.from_dict(payload)


def list_project_files() -> List[Path]:
    """List all saved project JSON files."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
