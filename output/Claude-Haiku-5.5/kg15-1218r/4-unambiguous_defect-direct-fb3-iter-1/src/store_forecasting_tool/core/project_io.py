"""Saving, loading and listing project files (JSON) and locating data files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from .project_models import Project

# src/store_forecasting_tool/core/project_io.py -> parents[2] is src/
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned or "project"


def project_path(name: str) -> Path:
    """Return the JSON path used to store a project with the given name."""
    return PROJECTS_DIR / f"{_safe_name(name)}.json"


def save_project(project: Project) -> Path:
    """Save a project as JSON under src/data/projects/ and return the file path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = project_path(project.name)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str) -> Project:
    """Load a project by stored name or by explicit JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_path(name_or_path)
        if not path.exists() and candidate.exists():
            path = candidate
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
