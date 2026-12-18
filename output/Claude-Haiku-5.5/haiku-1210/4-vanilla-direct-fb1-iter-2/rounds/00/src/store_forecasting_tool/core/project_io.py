"""Create, load, save and list project files stored as JSON under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def safe_name(name: str) -> str:
    """Convert a project name into a file-system friendly stem."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project name."""
    return PROJECTS_DIR / f"{safe_name(name)}.json"


def save_project(project: Project, path: Path | str | None = None) -> Path:
    """Save a project as JSON and return the written path."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: str) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(str(name_or_path))
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> list[str]:
    """Return the sorted names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
