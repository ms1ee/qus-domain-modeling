"""Save and load project files in JSON format under src/data/projects/."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from ..config import PROJECTS_DIR
from .project_models import Project


@dataclass
class ProjectRecord:
    """Project plus persistence metadata."""

    project_id: str
    name: str
    file_path: str
    created_at: datetime
    last_saved_at: datetime
    project: Project


def _slugify(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "_", name.strip()).strip("_")
    return slug or "project"


def project_file_path(name: str) -> Path:
    """Default JSON file location for a project name."""
    return PROJECTS_DIR / f"{_slugify(name)}.json"


def save_project(project: Project, record: Optional[ProjectRecord] = None) -> ProjectRecord:
    """Write the project to JSON and return its (updated) record."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    if record is None:
        record = ProjectRecord(
            project_id=uuid.uuid4().hex,
            name=project.name,
            file_path="",
            created_at=now,
            last_saved_at=now,
            project=project,
        )
    path = Path(record.file_path) if record.file_path else project_file_path(project.name)
    if record.file_path and Path(record.file_path).name != project_file_path(project.name).name:
        path = project_file_path(project.name)
    record.name = project.name
    record.project = project
    record.last_saved_at = now
    record.file_path = str(path)
    payload = {
        "project_id": record.project_id,
        "name": record.name,
        "file_path": record.file_path,
        "created_at": record.created_at.isoformat(),
        "last_saved_at": record.last_saved_at.isoformat(),
        "project": project.to_dict(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return record


def resolve_project_path(path_or_name: Union[str, Path]) -> Path:
    """Resolve a user supplied path, file name or project name to a JSON file."""
    candidate = Path(path_or_name)
    if candidate.is_file():
        return candidate
    in_dir = PROJECTS_DIR / candidate.name
    if in_dir.is_file():
        return in_dir
    by_name = project_file_path(str(path_or_name))
    if by_name.is_file():
        return by_name
    raise FileNotFoundError(f"Project file not found: {path_or_name}")


def load_project(path_or_name: Union[str, Path]) -> ProjectRecord:
    """Load a project JSON file into a ProjectRecord."""
    path = resolve_project_path(path_or_name)
    data = json.loads(path.read_text(encoding="utf-8"))
    project = Project.from_dict(data["project"])
    created = data.get("created_at")
    saved = data.get("last_saved_at")
    now = datetime.now()
    return ProjectRecord(
        project_id=str(data.get("project_id", uuid.uuid4().hex)),
        name=project.name,
        file_path=str(path),
        created_at=datetime.fromisoformat(created) if created else now,
        last_saved_at=datetime.fromisoformat(saved) if saved else now,
        project=project,
    )


def list_project_files() -> List[Path]:
    """All project JSON files currently stored."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
