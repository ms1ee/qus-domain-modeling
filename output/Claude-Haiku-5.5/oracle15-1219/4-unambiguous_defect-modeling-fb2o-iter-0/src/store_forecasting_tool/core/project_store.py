"""Save and load project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List

from .project_models import Project

# <task root>/src/data/projects
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return stem or "project"


def default_project_path(name: str) -> Path:
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, file_path: object = None) -> Path:
    """Save a project as JSON. Returns the written path."""
    if file_path is None:
        path = default_project_path(project.name)
    else:
        path = Path(file_path)
        if path.parent == Path("."):
            path = PROJECTS_DIR / path
        if path.suffix.lower() != ".json":
            path = path.with_suffix(".json")

    project.last_saved_at = datetime.now().isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(file_path: object) -> Project:
    """Load a project from a JSON file (absolute, relative or a name in PROJECTS_DIR)."""
    path = Path(file_path)
    if not path.exists() and not path.is_absolute():
        candidates = [PROJECTS_DIR / path, PROJECTS_DIR / f"{path.name}.json"]
        for candidate in candidates:
            if candidate.exists():
                path = candidate
                break
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_project_files() -> List[Path]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
