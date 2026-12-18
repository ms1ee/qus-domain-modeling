"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .project_models import Project

# core/ -> store_forecasting_tool/ -> src/
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Write the project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    project.last_saved_at = datetime.now()
    project.file_path = str(path)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: str) -> Project:
    """Load a project from a JSON file path or from a project name in PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = PROJECTS_DIR / f"{path_or_name}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_projects() -> List[str]:
    """Return the names of projects saved in PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
