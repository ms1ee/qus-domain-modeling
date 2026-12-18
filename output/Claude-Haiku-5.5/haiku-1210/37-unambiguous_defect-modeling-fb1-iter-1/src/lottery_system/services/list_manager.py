"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import os

from lottery_system.data.default_data import DEFAULT_LIST_LINES
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source: str | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.source = "default"
        return self._finalize(users, errors)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list (format: Name,Department per line)."""
        users, errors = self._load_from_path(path)
        self.source = path
        return self._finalize(users, errors)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file. Returns parsed users and format errors."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: unable to read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _split_line(self, line: str) -> list[str]:
        if "," in line:
            separator = ","
        elif "\t" in line:
            separator = "\t"
        else:
            return [line]
        return [part.strip() for part in line.split(separator)]

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = self._split_line(line)
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    "(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def _finalize(
        self, users: list[User], errors: list[str]
    ) -> tuple[list[User], list[str]]:
        valid, duplicates = self.validate_users(users)
        all_errors = list(errors)
        for dup in duplicates:
            all_errors.append(
                f"Duplicate Error: '{dup.name}' ({dup.department}) appears more than once and was removed"
            )
        return valid, all_errors

    def validate_users(
        self, users: list[User]
    ) -> tuple[list[User], list[User]]:
        """Split users into unique valid entries and duplicate entries."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to member count."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
