"""Participant list loading, verification and group extraction."""

from __future__ import annotations

import os
import re
from datetime import datetime

from lottery_system.defaults import DEFAULT_LIST_LINES
from lottery_system.models import User

_SEPARATOR_PATTERN = re.compile(r"[;,]")
_FORMAT_HINT = "expected 'Name;Department Group'"


class ListManager:
    """Loads participant lists and verifies their content."""

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.loaded_at: datetime | None = None
        self.users: list[User] = []

    # ----- loading -------------------------------------------------------
    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.source_type = "default"
        self.file_path = None
        self._finish_load(users)
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        self.source_type = "custom"
        self.file_path = path
        if not path or not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        users, errors = self._load_from_path(path)
        self._finish_load(users)
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file into users and format error messages."""
        try:
            lines = self._read_lines(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    # ----- verification --------------------------------------------------
    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid unique users, duplicate occurrences).

        The first occurrence of a name is kept as valid; later occurrences
        with the same name are reported as duplicates.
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
        """Return department group names mapped to their member counts."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))

    # ----- helpers -------------------------------------------------------
    def _finish_load(self, users: list[User]) -> None:
        self.users = list(users)
        self.loaded_at = datetime.now()

    @staticmethod
    def _read_lines(path: str) -> list[str]:
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"unsupported text encoding in '{path}'")

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(text)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' ({_FORMAT_HINT})"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors
