"""JSON project file storage under src/data/projects/."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name.strip()) or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project) -> Path:
    """Save a project as JSON and return the file path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    now = datetime.now().isoformat(timespec="seconds")
    created_at = now
    if path.exists():
        try:
            created_at = json.loads(path.read_text(encoding="utf-8")).get("createdAt", now)
        except (OSError, json.JSONDecodeError):
            created_at = now
    document = {
        "name": project.name,
        "filePath": str(path),
        "createdAt": created_at,
        "updatedAt": now,
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    document = json.loads(path.read_text(encoding="utf-8"))
    data = document.get("project", document)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """List the names (file stems) of stored projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
