"""Saving and loading project files in JSON format."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Union

from .project_models import Project

# src/store_forecasting_tool/core/project_io.py -> src/
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def _safe_filename(name: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("_")
    return safe or "project"


def save_project(project: Project) -> Path:
    """Save a project as JSON under src/data/projects/. Returns the file path."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = PROJECTS_DIR / f"{_safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name under src/data/projects/."""
    path = Path(path_or_name)
    if not path.exists():
        filename = str(path_or_name)
        if not filename.endswith(".json"):
            filename += ".json"
        candidate = PROJECTS_DIR / filename
        if candidate.exists():
            path = candidate
        else:
            raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_files() -> List[Path]:
    """List saved project JSON files."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
