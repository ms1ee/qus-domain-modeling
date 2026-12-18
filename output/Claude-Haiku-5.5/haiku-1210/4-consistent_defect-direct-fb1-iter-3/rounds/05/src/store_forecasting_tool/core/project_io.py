"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import PROJECTS_DIR, Project


def _safe_stem(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned or "project"


def project_path(name: str, directory: Path | None = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Path | None = None) -> Path:
    """Write the project to ``<projects dir>/<name>.json`` and return the path."""
    path = project_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def load_project(name_or_path: str | Path) -> Project:
    """Load a project either from an explicit JSON path or by project name."""
    candidate = Path(str(name_or_path))
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_project_names() -> list[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))
