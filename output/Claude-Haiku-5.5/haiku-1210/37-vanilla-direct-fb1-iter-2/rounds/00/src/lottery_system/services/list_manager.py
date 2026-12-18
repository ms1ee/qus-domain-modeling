"""Participant list loading, verification and group extraction."""
from __future__ import annotations

import os

from lottery_system import defaults
from lottery_system.models import User


class ListManager:
    """Loads participant lists from the built-in default or custom txt files."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._load_from_lines(defaults.DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line must be 'Name,Department Group'."""
        if not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a file and parse it into users, collecting error messages."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._load_from_lines(lines)

    def _load_from_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse raw lines. Blank lines are skipped; malformed lines are reported."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            normalized = text.replace("\uff0c", ",")  # full-width comma
            parts = [part.strip() for part in normalized.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Remove duplicate names, keeping the first occurrence.

        Returns (valid_users, duplicates) where duplicates are the later
        entries that were removed.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of people in each department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
