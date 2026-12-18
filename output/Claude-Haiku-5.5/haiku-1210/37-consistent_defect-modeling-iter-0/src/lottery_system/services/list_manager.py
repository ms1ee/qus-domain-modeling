"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Optional

from lottery_system.data.default_list import DEFAULT_LIST_TEXT
from lottery_system.models import User

_FIELD_SEPARATOR = re.compile(r"[,;]")
_FILE_ENCODINGS = ("utf-8-sig", "gbk")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self) -> None:
        self.source_mode: Optional[str] = None
        self.file_path: Optional[str] = None
        self.uploaded_at: Optional[datetime] = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        self.source_mode = "default"
        self.file_path = None
        self.uploaded_at = datetime.now()
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        self.source_mode = "custom"
        self.file_path = path
        self.uploaded_at = datetime.now()
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]

        lines: Optional[list[str]] = None
        for encoding in _FILE_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    lines = handle.read().splitlines()
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return [], [f"File Error: cannot read {path}: {exc}"]

        if lines is None:
            return [], [f"File Error: unsupported text encoding in {path}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            parts = [part.strip() for part in _FIELD_SEPARATOR.split(stripped)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{stripped}' "
                    f"(expected 'Name,Department Group', e.g. 'Zhang San;Technology Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to number of members."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
