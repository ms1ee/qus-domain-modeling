"""JSON persistence of project files under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def sanitize_file_stem(name: str) -> str:
    """Turn a store name into a safe file name stem."""
    stem = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Default JSON path for a project with the given name."""
    return PROJECTS_DIR / f"{sanitize_file_stem(name)}.json"


def _resolve_path(file_path: Union[str, Path]) -> Path:
    path = Path(file_path)
    if path.suffix == "":
        path = Path(str(path) + ".json")
    if not path.is_absolute() and len(path.parts) == 1:
        path = PROJECTS_DIR / path
    return path


def save_project(project: Project, file_path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    path = _resolve_path(file_path) if file_path else project_file_path(project.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(file_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file (a bare name is looked up in PROJECTS_DIR)."""
    path = _resolve_path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict) and "project" in data and isinstance(data["project"], dict):
        data = data["project"]
    if not isinstance(data, dict):
        raise ValueError(f"invalid project file: {path}")
    return Project.from_dict(data)


def list_project_files() -> List[Path]:
    """List JSON project files stored in PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
