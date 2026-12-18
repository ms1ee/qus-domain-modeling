"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import os
import re

from lottery_system.data import DEFAULT_PARTICIPANT_LINES
from lottery_system.models import User, normalize

_FIELD_SPLIT = re.compile(r"[,;\uff0c]")


class ListManager:
    """Loads participant lists from built-in data or custom txt files."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        return self._parse_lines(DEFAULT_PARTICIPANT_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        content = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    content = handle.read()
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return [], [f"File Error: cannot read '{path}': {exc}"]
        if content is None:
            return [], [f"File Error: cannot decode '{path}' (expected UTF-8 or GBK text)."]
        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            user = self._parse_line(line)
            if user is None:
                errors.append(
                    f"Format Error at Line {lineno}: '{line}' (expected 'Name,Department Group')"
                )
            else:
                users.append(user)
        return users, errors

    @staticmethod
    def _parse_line(line: str) -> User | None:
        parts = [part.strip() for part in _FIELD_SPLIT.split(line)]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            return None
        return User(name=parts[0], department=parts[1])

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is valid;
        later occurrences are reported as duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize(user.name)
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
        return dict(sorted(counts.items(), key=lambda item: item[0].casefold()))
