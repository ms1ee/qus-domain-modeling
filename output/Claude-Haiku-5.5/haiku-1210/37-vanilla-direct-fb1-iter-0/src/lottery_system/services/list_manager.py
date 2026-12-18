"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os

from lottery_system import data
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.users: list[User] = []
        self.errors: list[str] = []

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(data.DEFAULT_USER_LINES.splitlines())
        self.users = list(users)
        self.errors = list(errors)
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        if path is None or not str(path).strip():
            return [], ["File Error: no file path provided."]
        cleaned = str(path).strip().strip('"').strip("'")
        if not os.path.isfile(cleaned):
            return [], [f"File Error: file not found: {cleaned}"]
        return self._load_from_path(cleaned)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        text = self._decode(raw)
        return self._parse_lines(text.splitlines())

    @staticmethod
    def _decode(raw: bytes) -> str:
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("gb18030", errors="replace")

    @staticmethod
    def _parse_lines(lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for lineno, raw_line in enumerate(lines, start=1):
            content = raw_line.strip()
            if not content:
                continue
            normalized = content.replace("\uff0c", ",")  # full-width comma
            parts = [part.strip() for part in normalized.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {lineno}: '{content}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
