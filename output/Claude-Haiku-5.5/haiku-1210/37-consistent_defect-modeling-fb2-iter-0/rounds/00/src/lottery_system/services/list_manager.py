"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import re

from lottery_system.data import DEFAULT_USERS
from lottery_system.models import User

_SEPARATOR_PATTERN = re.compile(r"[;,]")


class ListManager:
    """Loads participant lists from the built-in default or a custom txt file."""

    def __init__(self) -> None:
        self.loading_mode: str | None = None
        self.source_file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        self.loading_mode = "default"
        self.source_file_path = None
        self.is_valid = True
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' or 'Name;Department Group'.

        Returns all correctly formatted users (duplicates included, so they can be
        validated separately) and a list of error messages.
        """
        users, errors = self._load_from_path(path)
        self.loading_mode = "custom"
        self.source_file_path = str(path)
        _, duplicates = self.validate_users(users)
        self.is_valid = not errors and not duplicates and bool(users)
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse a txt file into users and format error messages."""
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _SEPARATOR_PATTERN.split(line)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error on Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group' or 'Name;Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is valid; later occurrences are duplicates.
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

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group name to member count."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
