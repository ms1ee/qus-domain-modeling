"""Create, save, load and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip()).strip("._")
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Path of the JSON file for a project name."""
    return PROJECTS_DIR / f"{_safe_file_stem(name)}.json"


def save_project(project: Project) -> Path:
    """Save a project to src/data/projects/<name>.json and return the file path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name)
    now = datetime.now().isoformat(timespec="seconds")
    created_at = now
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            created_at = old.get("meta", {}).get("created_at", now)
        except (json.JSONDecodeError, OSError, AttributeError):
            created_at = now
    payload = {
        "meta": {"name": project.name, "created_at": created_at, "updated_at": now},
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a saved project name."""
    candidate = Path(str(path_or_name))
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name))
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    payload = json.loads(candidate.read_text(encoding="utf-8"))
    data = payload["project"] if isinstance(payload, dict) and "project" in payload else payload
    if not isinstance(data, dict):
        raise ValueError("project file does not contain a JSON object")
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
