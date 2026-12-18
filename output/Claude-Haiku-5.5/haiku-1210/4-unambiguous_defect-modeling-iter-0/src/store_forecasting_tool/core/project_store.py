"""Load and save project files (JSON) under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"


def ensure_projects_dir() -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name)).strip("_")
    return stem or "project"


def build_project_path(name: str) -> Path:
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target = Path(path) if path else build_project_path(project.name)
    if not target.is_absolute() and path is not None and not target.parent.exists():
        target = PROJECTS_DIR / target
    if target.suffix.lower() != ".json":
        target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    project.file_path = str(target)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name under PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        alt = PROJECTS_DIR / candidate
        if not alt.suffix:
            alt = alt.with_suffix(".json")
        if alt.exists():
            candidate = alt
        else:
            alt2 = build_project_path(str(path_or_name))
            if alt2.exists():
                candidate = alt2
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_project_files() -> List[Path]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
