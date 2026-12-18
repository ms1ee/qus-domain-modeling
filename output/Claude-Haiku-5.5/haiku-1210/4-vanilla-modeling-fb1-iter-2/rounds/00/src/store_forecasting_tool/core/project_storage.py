"""JSON project file persistence under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return stem or "project"


def save_project(project: Project, directory: Optional[str | Path] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    project.file_path = str(path)
    project.last_saved_at = datetime.now()
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file (absolute, relative to cwd, or under PROJECTS_DIR)."""
    candidate = Path(path)
    if not candidate.is_file() and not candidate.is_absolute():
        candidate = PROJECTS_DIR / candidate
    if not candidate.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(candidate)
    return project


def list_project_files(directory: Optional[str | Path] = None) -> List[Path]:
    """List saved project JSON files."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.is_dir():
        return []
    return sorted(target_dir.glob("*.json"))
