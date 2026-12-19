"""Participant list loading, validation and group information."""

from __future__ import annotations

import re

from lottery_system.data import DEFAULT_USERS
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.is_valid: bool = False
        self.validation_errors: list[str] = []

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        self.source_mode = "default"
        self.file_path = None
        users = [User(name=name, department=dept) for name, dept in DEFAULT_USERS]
        self.validation_errors = []
        self.is_valid = True
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' or 'Name;Department Group'."""
        self.source_mode = "custom"
        self.file_path = path
        users, errors = self._load_from_path(path)
        self.validation_errors = list(errors)
        self.is_valid = not errors and bool(users)
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})"]

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in re.split(r"[,;]", line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). Only the first occurrence of a name is kept as valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = " ".join(user.name.split()).casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        self.is_valid = not duplicates and not self.validation_errors
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of members per department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
