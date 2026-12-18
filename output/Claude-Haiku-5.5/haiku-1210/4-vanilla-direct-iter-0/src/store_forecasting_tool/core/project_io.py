"""JSON project persistence and data file locations."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name inside the projects directory."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def save_project(project: Project, path: Union[str, Path, None] = None) -> Path:
    """Save a project as JSON. Returns the written file path."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by project name (from the projects directory) or by JSON path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        target = candidate
    else:
        target = project_file_path(str(name_or_path))
    if not target.exists():
        raise FileNotFoundError(f"Project file not found: {target}")
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """List the stored project names (file stems)."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
