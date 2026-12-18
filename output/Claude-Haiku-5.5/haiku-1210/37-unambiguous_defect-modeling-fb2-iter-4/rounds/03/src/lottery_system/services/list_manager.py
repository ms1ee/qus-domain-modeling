"""Participant list loading, verification and group extraction."""

from __future__ import annotations

import re

from lottery_system.config import DEFAULT_PARTICIPANTS
from lottery_system.models import User, normalize_text

_FIELD_SEPARATOR = re.compile(r"[,\t]")


class ListManager:
    """Loads participant lists from the built-in default or custom txt files.

    Custom file format: one participant per line, "name,department"
    (a tab may be used instead of the comma). Blank lines and lines starting
    with '#' are ignored. The file may be UTF-8 with or without BOM.
    """

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_number, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _FIELD_SEPARATOR.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error: Line {line_number} '{line}' "
                    "(expected 'name,department')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence of each name) and duplicates."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = normalize_text(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department -> number of members, in order of first appearance."""
        display_names: dict[str, str] = {}
        counts: dict[str, int] = {}
        for user in users:
            key = normalize_text(user.department)
            if key not in display_names:
                display_names[key] = user.department
                counts[key] = 0
            counts[key] += 1
        return {display_names[key]: count for key, count in counts.items()}
