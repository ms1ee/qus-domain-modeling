"""Participant list loading, verification and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system.models import User

# Built-in default team building list: (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Cheng Ru Group"),
    ("Jin Duo", "Cheng Ru Group"),
    ("Ma Jiaqi", "Product Department"),
    ("Li Bin", "Technology Department"),
    ("Zhang San", "Technology Department"),
    ("Wang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Zhou Ling", "Product Department"),
    ("Wu Tao", "Marketing Department"),
    ("Zheng Xin", "Marketing Department"),
    ("Feng Lei", "Marketing Department"),
    ("Xu Ming", "Cheng Ru Group"),
    ("Han Mei", "Cheng Ru Group"),
    ("Tang Yu", "Human Resources Department"),
    ("Deng Fei", "Human Resources Department"),
    ("Cao Jing", "Finance Department"),
    ("Peng Hui", "Finance Department"),
    ("Lu Bo", "Operations Department"),
    ("Xiao Yan", "Operations Department"),
]

_SEPARATOR_RE = re.compile(r"[,;]")


class ListManager:
    """Loads and verifies the participant list."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in default team building list and no errors."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' or 'Name;Department Group'."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse the file at path. Format errors are reported with their line number."""
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                lines = fh.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in _SEPARATOR_RE.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence of each name) and duplicates."""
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

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group -> number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
