"""Save, load and list project files stored as JSON."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Union

from ..core.paths import PROJECTS_DIR
from ..core.project_models import Project


def _project_file(name: str) -> Path:
    stem = name[:-5] if name.endswith(".json") else name
    return PROJECTS_DIR / f"{stem}.json"


def save_project(project: Project) -> Path:
    """Save a project to ``src/data/projects/<name>.json`` and return the path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = _project_file(project.name)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by stored name or by explicit JSON file path."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        path = _project_file(str(name_or_path))
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
