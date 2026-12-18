"""JSON project persistence under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path

from .project_models import Project

_DATA_ROOT = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR: Path = _DATA_ROOT / "projects"
TEMPLATE_PATH: Path = _DATA_ROOT / "template.csv"

_INVALID_FILENAME_CHARS = '<>:"/\\|?*'


def safe_filename(name: str) -> str:
    """Make a project name safe for use as a file name."""
    cleaned = "".join("_" if ch in _INVALID_FILENAME_CHARS else ch for ch in name).strip()
    return cleaned or "unnamed_project"


def project_file_path(name: str, directory: Path | str | None = None) -> Path:
    """Return the JSON file path for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{safe_filename(name)}.json"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Save a project to a JSON file and return the written path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path, directory: Path | str | None = None) -> Project:
    """Load a project by name (from the projects directory) or by file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path), directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Path | str | None = None) -> list[str]:
    """Return the names of all saved projects."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
