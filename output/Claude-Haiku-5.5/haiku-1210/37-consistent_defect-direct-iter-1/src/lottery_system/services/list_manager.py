"""Participant list loading, validation and group extraction."""

import os
import re

from ..config import DEFAULT_USER_LINES
from ..models import User

_SPLIT_PATTERN = re.compile(r"[,;]")
_ENCODINGS = ("utf-8-sig", "gbk")


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_USER_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the operator."""
        cleaned = (path or "").strip().strip('"').strip("'")
        if not cleaned:
            return [], ["Format Error: no file path provided."]
        return self._load_from_path(cleaned)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'."""
        if not os.path.isfile(path):
            return [], [f"File not found: {path}"]

        content = None
        for encoding in _ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    content = handle.read()
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return [], [f"Unable to read file '{path}': {exc}"]

        if content is None:
            return [], [f"Unable to decode file '{path}' (unsupported encoding)."]

        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _SPLIT_PATTERN.split(line, maxsplit=1)
            if len(parts) != 2:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            name = parts[0].strip()
            department = parts[1].strip()
            if not name or not department:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(name and department group must not be empty)"
                )
                continue
            users.append(User(name, department))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Remove duplicate names (first occurrence kept).

        Returns (valid_users, duplicates).
        """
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
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group -> number of people, in first-seen order."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
