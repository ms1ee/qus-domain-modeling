"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import re

from lottery_system.defaults import DEFAULT_USERS
from lottery_system.models import User

_DELIMITER_PATTERN = re.compile(r"[,;，；]")


class ListManager:
    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, dept) for name, dept in DEFAULT_USERS]
        valid, duplicates = self.validate_users(users)
        errors = self._duplicate_messages(duplicates)
        return valid, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        valid, duplicates = self.validate_users(users)
        errors = list(errors) + self._duplicate_messages(duplicates)
        return valid, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse 'Name,Department Group' lines. Returns parsed users and error messages."""
        try:
            text = self._read_text(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = [p.strip() for p in _DELIMITER_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    @staticmethod
    def _read_text(path: str) -> str:
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                return fh.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as fh:
                return fh.read()

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Keep first occurrence of each name; return (valid_users, duplicates)."""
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
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts

    @staticmethod
    def _duplicate_messages(duplicates: list[User]) -> list[str]:
        return [
            f"Duplicate Name: '{u.name}' ({u.department}) appears more than once and was ignored"
            for u in duplicates
        ]
