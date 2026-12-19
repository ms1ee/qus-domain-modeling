"""Load and save project files (JSON) under src/data/projects/."""
from __future__ import annotations

import json
from pathlib import Path

from .project_models import Project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"


def ensure_projects_dir() -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def project_path(name: str) -> Path:
    return PROJECTS_DIR / f"{name}.json"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project as JSON. Defaults to src/data/projects/<name>.json."""
    target = Path(path) if path is not None else project_path(project.name)
    if path is None:
        ensure_projects_dir()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: str | Path) -> Project:
    """Load a project from a file path or from a project name under the projects directory."""
    candidate = Path(name_or_path)
    if not candidate.exists():
        candidate = project_path(str(name_or_path))
        if not candidate.exists() and candidate.suffix != ".json":
            candidate = PROJECTS_DIR / f"{name_or_path}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with candidate.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects() -> list[str]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
