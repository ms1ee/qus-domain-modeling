"""Name list loading, validation and group extraction."""

from __future__ import annotations

import os
from collections import Counter

from lottery_system.config import DEFAULT_USERS
from lottery_system.models import User


class ListManager:
    """Loads and validates the candidate list."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list in the format 'Name,Department Group' per line."""
        if not isinstance(path, str) or not path.strip():
            return [], ["File path cannot be empty."]
        cleaned = os.path.expanduser(path.strip().strip('"').strip("'"))
        if not os.path.isfile(cleaned):
            return [], [f"File not found: {cleaned}"]
        if not cleaned.lower().endswith(".txt"):
            return [], ["Unsupported file type: only .txt files are accepted."]
        return self._load_from_path(cleaned)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a file; malformed lines are reported as errors and skipped."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"Read Error: cannot read file '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group -> number of people."""
        counter = Counter(user.department for user in users)
        return dict(sorted(counter.items()))
