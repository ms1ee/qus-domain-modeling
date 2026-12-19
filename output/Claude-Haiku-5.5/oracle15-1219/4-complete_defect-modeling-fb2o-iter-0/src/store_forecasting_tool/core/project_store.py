"""JSON project persistence under src/data/projects/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PACKAGE_DIR.parent
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

PathLike = Union[str, Path]


def _safe_filename(name: str) -> str:
    cleaned = "".join(
        ch if (ch.isalnum() or ch in "-_ ") else "_" for ch in name
    ).strip().replace(" ", "_")
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    """Default JSON file path for a project name."""
    return PROJECTS_DIR / f"{_safe_filename(name)}.json"


def _resolve(path_like: PathLike) -> Path:
    path = Path(path_like)
    if path.suffix == "":
        path = path.with_suffix(".json")
    if not path.is_absolute() and len(path.parts) == 1:
        path = PROJECTS_DIR / path.name
    return path


def save_project(project: Project, path: Optional[PathLike] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target = _resolve(path) if path is not None else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.last_saved_at = datetime.now().isoformat(timespec="seconds")
    project.file_path = str(target)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path: PathLike) -> Project:
    """Load a project from a JSON file (name or path)."""
    target = _resolve(path)
    if not target.exists():
        raise FileNotFoundError(f"project file not found: {target}")
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(target)
    return project


def list_projects() -> List[Path]:
    """List all saved project JSON files."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob("*.json"))
