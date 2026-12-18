"""JSON project persistence under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional, Union

from .project_models import Project

# <task root>/src/store_forecasting_tool/core/project_io.py -> parents[3] is the task root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "src" / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem.strip("_") or "project"


def project_file_path(name_or_path: Union[str, Path], directory: Optional[Path] = None) -> Path:
    """Resolve a project name or file path to a JSON file path."""
    base = Path(directory) if directory else PROJECTS_DIR
    candidate = Path(name_or_path)
    if candidate.is_file():
        return candidate
    stem = candidate.stem if candidate.suffix.lower() == ".json" else str(name_or_path)
    return base / f"{_safe_stem(stem)}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written path."""
    base = Path(directory) if directory else PROJECTS_DIR
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{_safe_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Path] = None) -> Project:
    """Load a project from a JSON file (by name or path)."""
    path = project_file_path(name_or_path, directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """Return the names of saved project files (without extension)."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
