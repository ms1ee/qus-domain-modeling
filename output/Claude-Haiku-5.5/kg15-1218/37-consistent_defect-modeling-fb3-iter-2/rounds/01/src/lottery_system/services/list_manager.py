"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system import config
from lottery_system.models import User

_SEPARATOR_RE = re.compile(r"[,;]")


def parse_line(line: str) -> User | None:
    """Parse a "Name,Department Group" (or "Name;Department Group") line.

    Returns None when the line does not contain exactly two non-empty fields.
    """
    parts = [part.strip() for part in _SEPARATOR_RE.split(line)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    return User(parts[0], parts[1])


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, line in enumerate(config.DEFAULT_USER_LINES, start=1):
            user = parse_line(line)
            if user is None:
                errors.append(f"Format Error at Line {line_no}: '{line}'")
            else:
                users.append(user)
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read users from a txt file. Each line: "Name,Department Group"."""
        if not path or not os.path.isfile(path):
            return [], [f"File not found: {path}"]
        try:
            with open(path, encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"Read Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            user = parse_line(raw)
            if user is None:
                errors.append(
                    f"Format Error at Line {line_no}: '{raw.strip()}' "
                    "(expected 'Name,Department Group')"
                )
            else:
                users.append(user)
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users and duplicate entries.

        The first occurrence of a name is valid; later occurrences are duplicates.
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
        """Return the number of people in each department group."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
