"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.defaults import DEFAULT_USER_LINES
from lottery_system.models import User

_SEPARATOR = re.compile(r"[,;]")


def _norm(text: str) -> str:
    return text.strip().casefold()


def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
    """Parse 'Name,Department' lines into users and format error messages."""
    users: list[User] = []
    errors: list[str] = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        parts = _SEPARATOR.split(line)
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            errors.append(
                f"Format Error at Line {line_no}: '{line}' "
                "(expected 'Name,Department Group')"
            )
            continue
        users.append(User(name=parts[0].strip(), department=parts[1].strip()))
    return users, errors


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        return _parse_lines(list(DEFAULT_USER_LINES))

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return _parse_lines(lines)

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). Only first occurrence of a name is valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = _norm(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
