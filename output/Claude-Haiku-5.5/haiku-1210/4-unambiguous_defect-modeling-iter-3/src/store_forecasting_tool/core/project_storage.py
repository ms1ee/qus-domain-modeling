"""JSON persistence of projects under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip(), flags=re.UNICODE).strip("_")
    return stem or "project"


def project_file_path(project_name: str, directory: str | Path | None = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{_safe_stem(project_name)}.json"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written file path."""
    project.touch()
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List all project JSON files in the projects directory."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(base.glob("*.json"))
