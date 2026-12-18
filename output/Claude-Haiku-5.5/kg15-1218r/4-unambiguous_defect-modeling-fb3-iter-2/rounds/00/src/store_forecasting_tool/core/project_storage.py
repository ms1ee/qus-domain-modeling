"""Create, load and save project files in JSON format under src/data/projects/."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE).strip("_")
    return stem or "project"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as ``<name>.json`` and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List saved project JSON files in the project directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
