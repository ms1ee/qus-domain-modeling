"""Save, load and list project files stored as JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE)
    return stem.strip("_") or "project"


def _resolve_dir(directory: Optional[Path]) -> Path:
    return Path(directory) if directory is not None else PROJECTS_DIR


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path used for a project name."""
    return _resolve_dir(directory) / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = _resolve_dir(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = project_file_path(project.name, target_dir)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path: Path) -> Project:
    """Load a project from a JSON file."""
    with open(Path(path), "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_project_files(directory: Optional[Path] = None) -> List[Path]:
    """List all project JSON files in the projects directory."""
    target_dir = _resolve_dir(directory)
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
