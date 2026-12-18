"""Load and save project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
from pathlib import Path

from .paths import PROJECTS_DIR
from .project_models import Project


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save the project as <name>.json and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{project.name}.json"
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_project(name_or_path: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project from a JSON path or from a project name in the projects directory."""
    candidate = Path(name_or_path)
    if not candidate.exists():
        base = Path(directory) if directory else PROJECTS_DIR
        if candidate.suffix == ".json":
            candidate = base / candidate.name
        else:
            candidate = base / f"{name_or_path}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects(directory: str | Path | None = None) -> list[str]:
    """Return the names of all saved projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
