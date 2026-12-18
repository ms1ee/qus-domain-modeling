"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.models import User

# Accept common ASCII and full-width separators between name and department.
_SEPARATOR_PATTERN = re.compile(r"[,;，；]")

DEFAULT_LIST_ROWS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Chen Qixian", "Cheng Ru group"),
    ("Jin Duo", "Cheng Ru group"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Xu Yan", "Cheng Ru group"),
    ("Gao Peng", "Cheng Ru group"),
    ("Li Bin", "Marketing Department"),
    ("Zheng Hao", "Marketing Department"),
    ("Liang Mei", "Marketing Department"),
    ("Wu Jing", "Finance Department"),
    ("Feng Lei", "Finance Department"),
    ("Han Xue", "Human Resources Department"),
    ("Tang Yu", "Human Resources Department"),
]


class ListManager:
    """Loads and validates the participant list."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building list and an error list (empty)."""
        users = [User(name, department) for name, department in DEFAULT_LIST_ROWS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_no, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(stripped)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{stripped}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid entries and duplicate entries.

        The first occurrence of each name is kept as valid; later occurrences
        are returned as duplicates.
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
        """Return a mapping of department group name to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
