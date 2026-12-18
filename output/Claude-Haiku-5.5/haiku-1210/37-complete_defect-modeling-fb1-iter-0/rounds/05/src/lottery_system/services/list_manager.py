"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from datetime import datetime

from lottery_system.data.defaults import DEFAULT_LIST_LINES
from lottery_system.models import User


class ListManager:
    LOAD_MODE_DEFAULT = "default"
    LOAD_MODE_CUSTOM = "custom"

    def __init__(self):
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.loaded_at: datetime | None = None
        self.total_count: int = 0

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self._record(self.LOAD_MODE_DEFAULT, None, len(users))
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list (each line: 'Name,Department Group')."""
        users, errors = self._load_from_path(path)
        self._record(self.LOAD_MODE_CUSTOM, path, len(users))
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            content = raw.strip()
            if not content:
                continue
            parts = content.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_number}: Format Error - '{content}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is kept as valid; later occurrences
        of the same name are reported as duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group -> number of people, sorted by group name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))

    def _record(self, mode: str, path: str | None, count: int) -> None:
        self.load_mode = mode
        self.source_file_path = path
        self.loaded_at = datetime.now()
        self.total_count = count
