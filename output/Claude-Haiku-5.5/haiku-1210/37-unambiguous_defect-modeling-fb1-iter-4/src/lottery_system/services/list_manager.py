"""Participant list loading, validation and group extraction."""

import os
import re

from lottery_system.config import DEFAULT_LIST_TEXT
from lottery_system.models import User

_SPLIT_PATTERN = re.compile(r"[,\t]")


class ListManager:
    """Loads participant lists from the built-in default or a custom txt file."""

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.validation_status: str = "NOT_LOADED"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        self.load_mode = "DEFAULT"
        self.source_file_path = None
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        self.load_mode = "CUSTOM"
        self.source_file_path = path
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _split_fields(stripped: str) -> list[str]:
        if _SPLIT_PATTERN.search(stripped):
            return [part.strip() for part in _SPLIT_PATTERN.split(stripped)]
        # Fallback: whitespace-separated "Name Department" with exactly two fields.
        tokens = stripped.split()
        if len(tokens) == 2:
            return tokens
        return [stripped]

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = self._split_fields(stripped)
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{stripped}' "
                    "(expected format: Name,Department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). Only the first occurrence of a name is valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        self.validation_status = "VALID" if not duplicates else "HAS_DUPLICATES"
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
