"""JSON project file creation, loading and saving (src/data/projects/)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project
from .validators import raise_if_invalid

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|]+', "_", str(name).strip())
    return stem or "project"


def project_path(name: str) -> Path:
    """Default JSON path for a project name inside PROJECTS_DIR."""
    return PROJECTS_DIR / f"{_safe_stem(name)}.json"


def create_project(**fields) -> Project:
    """Create a project from keyword fields and validate it."""
    project = Project(**fields)
    raise_if_invalid(project)
    return project


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Write the project as JSON and return the written path."""
    if path is None:
        target = project_path(project.name)
    else:
        target = Path(path)
        if not target.suffix:
            target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return target


def load_project(name_or_path: str | Path) -> Project:
    """Load a project by file path or by project name stored in PROJECTS_DIR."""
    candidate = Path(str(name_or_path))
    if candidate.is_file():
        path = candidate
    else:
        path = project_path(str(name_or_path))
    if not path.is_file():
        raise FileNotFoundError(f"project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    raise_if_invalid(project)
    return project


def list_saved_projects() -> list[str]:
    """Return the names (file stems) of all saved project files."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
