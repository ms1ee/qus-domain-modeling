"""Participant list loading, validation and group extraction."""

import os
from datetime import datetime

from lottery_system.default_data import DEFAULT_PARTICIPANTS_TEXT
from lottery_system.models import User


class ListManager:
    """Loads participant lists from the built-in data or a custom txt file.

    Line format: ``Name,Department``. Blank lines and lines starting with
    ``#`` are ignored. Any other malformed line produces a
    "Format Error" message naming the line as "Line N".
    """

    def __init__(self):
        self.source_mode: str | None = None
        self.loaded_at: datetime | None = None
        self.file_path: str | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(DEFAULT_PARTICIPANTS_TEXT.splitlines())
        self.source_mode = "default"
        self.file_path = None
        self.loaded_at = datetime.now()
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        self.source_mode = "custom"
        self.file_path = str(path)
        self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        full_path = os.path.expanduser(str(path))
        if not os.path.isfile(full_path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(full_path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            return [], ["File Format Error: file is not valid UTF-8 text"]
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department', got '{line}'"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    @staticmethod
    def validate_users(users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). Duplicates are the later occurrences
        of an already-seen name; only the first occurrence stays valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().lower()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    @staticmethod
    def get_group_info(users) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0].lower()))
