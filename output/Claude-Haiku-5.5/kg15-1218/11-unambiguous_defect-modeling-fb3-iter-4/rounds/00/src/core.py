"""Shared platform metadata, user identity and command execution records."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Union

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"


@dataclass(frozen=True)
class Platform:
    """Describes the platform itself (Platform entity of the domain model)."""

    name: str = "Localized Data Processing and Automated Testing Platform"
    version: str = "1.0.0"
    execution_mode: str = "command-line"


@dataclass(frozen=True)
class UserIdentity:
    """Identity of the person submitting a run (employee ID and name)."""

    employee_id: str = "UNKNOWN"
    name: str = "UNKNOWN"


@dataclass(frozen=True)
class CommandExecution:
    """Record of one command-line execution."""

    command_line: str
    executed_at: str
    exit_code: int
    employee_id: str
    name: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "commandLine": self.command_line,
            "executedAt": self.executed_at,
            "exitCode": self.exit_code,
            "employeeId": self.employee_id,
            "name": self.name,
        }


def now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append_execution_record(record: CommandExecution, archive_path: Union[str, Path]) -> Path:
    """Append a command execution record to a JSON-lines archive file."""
    path = Path(archive_path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
    return path
