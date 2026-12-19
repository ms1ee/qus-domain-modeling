"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system.models import User, normalize

DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Chen Qixian", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Jin Duo", "Product Department"),
    ("Sun Qi", "Marketing Department"),
    ("Zhou Ba", "Marketing Department"),
    ("Wu Jiu", "Marketing Department"),
    ("Li Bin", "Operations Department"),
    ("Zheng Shi", "Operations Department"),
    ("Feng Yi", "Operations Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Wang Lei", "Cheng Ru Group"),
    ("Zhao Min", "Cheng Ru Group"),
    ("Sun Hao", "Cheng Ru Group"),
    ("Qian Ming", "Finance Department"),
    ("Han Xue", "Finance Department"),
    ("Lin Yu", "Human Resources Department"),
    ("Gao Yang", "Human Resources Department"),
    ("Xu Ran", "Administration Department"),
    ("Deng Hui", "Administration Department"),
]

_LINE_SPLIT = re.compile(r"[,;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    LOAD_MODE_DEFAULT = "default"
    LOAD_MODE_CUSTOM = "custom"

    def __init__(self):
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.validation_status: str = "not_loaded"
        self.total_count: int = 0

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, dept) for name, dept in DEFAULT_USERS]
        self.load_mode = self.LOAD_MODE_DEFAULT
        self.source_file_path = None
        self.total_count = len(users)
        self.validation_status = "valid"
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' (';' also accepted)."""
        self.load_mode = self.LOAD_MODE_CUSTOM
        self.source_file_path = path
        users, errors = self._load_from_path(path)
        self.total_count = len(users)
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file into users. Returns (users, errors)."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            parts = [p.strip() for p in _LINE_SPLIT.split(line, maxsplit=1)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {lineno}: '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates). The first occurrence of a name is kept."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to number of members."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
