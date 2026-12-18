"""Participant list loading, verification and group extraction."""
from __future__ import annotations

import re

from lottery_system.defaults import DEFAULT_LIST_LINES
from lottery_system.models import User

_SEPARATOR_PATTERN = re.compile(r"[,\t|]")
_WHITESPACE_PATTERN = re.compile(r"\s+")


class ListManager:
    """Loads participant lists and verifies them."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it line by line."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, TypeError, ValueError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _split_fields(self, text: str) -> list[str]:
        if _SEPARATOR_PATTERN.search(text):
            return [part.strip() for part in _SEPARATOR_PATTERN.split(text)]
        # No explicit separator: accept exactly "Name Department" (two tokens).
        return [part.strip() for part in _WHITESPACE_PATTERN.split(text) if part.strip()]

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse 'Name,Department' lines. Blank lines and '#' comments are skipped."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            parts = self._split_fields(text)
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    f"(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence kept) and duplicates."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen_names: set[str] = set()
        for user in users:
            if user.name in seen_names:
                duplicates.append(user)
            else:
                seen_names.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department name -> number of people in that department."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
