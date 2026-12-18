"""Load and save project files (JSON) under src/data/projects/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .project_models import Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


def safe_filename(name: str) -> str:
    """Convert a project name into a safe file name stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Path | str | None = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{safe_filename(project.name)}.json"
    path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def load_project(name_or_path: str | Path) -> Project:
    """Load a project from a JSON file path or from a project name.

    Raises:
        FileNotFoundError: if no matching project file exists.
    """
    text = str(name_or_path)
    candidates: list[Path] = []
    path = Path(text)
    if path.suffix.lower() == ".json":
        candidates.append(path)
    candidates.append(PROJECTS_DIR / f"{safe_filename(text)}.json")
    for candidate in candidates:
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project not found: {text}")


def list_projects() -> list[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
