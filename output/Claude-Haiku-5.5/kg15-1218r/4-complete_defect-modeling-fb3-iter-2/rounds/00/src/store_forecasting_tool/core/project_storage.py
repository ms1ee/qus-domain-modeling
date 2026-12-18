"""Saving, loading and listing project JSON files under src/data/projects/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .config import PROJECTS_DIR
from .project_models import Project


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return stem or "project"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    project.last_saved_at = datetime.now().isoformat(timespec="seconds")
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: Path | str) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: Path | str | None = None) -> list[Path]:
    """List all project JSON files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
