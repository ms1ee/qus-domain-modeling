"""Participant list loading, verification and group extraction."""

import os
import re

from lottery_system.constants import DEFAULT_PARTICIPANT_LINES
from lottery_system.models import User

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self):
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.is_verified: bool = False
        self.total_count: int = 0

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        self.source_type = "default"
        self.file_path = None
        users, errors = self._parse_lines(DEFAULT_PARTICIPANT_LINES)
        self.total_count = len(users)
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' (';' also accepted)."""
        cleaned = path.strip().strip('"').strip("'")
        cleaned = os.path.expanduser(cleaned)
        self.source_type = "custom"
        self.file_path = cleaned
        return self._load_from_path(cleaned)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse its lines."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            lines = self._read_lines(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        users, errors = self._parse_lines(lines)
        self.total_count = len(users)
        return users, errors

    @staticmethod
    def _read_lines(path: str) -> list[str]:
        try:
            with open(path, encoding="utf-8-sig") as handle:
                return handle.read().splitlines()
        except UnicodeDecodeError:
            with open(path, encoding="gbk", errors="replace") as handle:
                return handle.read().splitlines()

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(text)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{text}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid unique users and duplicate entries.

        The first occurrence of each name is kept as valid; later occurrences
        are returned as duplicates.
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
        self.is_verified = True
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group names mapped to their member counts (sorted by name)."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
