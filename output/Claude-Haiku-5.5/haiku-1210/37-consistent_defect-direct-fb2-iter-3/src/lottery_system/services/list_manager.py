"""Participant list loading, validation and group statistics."""

import os
import re

from lottery_system.models import User, normalize

DEFAULT_USERS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Peng Jie", "Technology Department"),
    ("Chen Qixian", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Cao Wei", "Product Department"),
    ("Jin Duo", "Marketing Department"),
    ("Zheng Xin", "Marketing Department"),
    ("Feng Lei", "Marketing Department"),
    ("Ma Jiaqi", "Administration Department"),
    ("Han Mei", "Administration Department"),
    ("Li Bin", "Human Resources Department"),
    ("Xu Ming", "Human Resources Department"),
    ("Tang Yu", "Finance Department"),
    ("Deng Hui", "Finance Department"),
    ("Wang Fang", "Cheng Ru Group"),
    ("Liu Yang", "Cheng Ru Group"),
    ("Sun Hao", "Cheng Ru Group"),
    ("Zhou Ting", "Cheng Ru Group"),
    ("Wu Jun", "Cheng Ru Group"),
]


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file where each line is 'Name,Department Group' or 'Name;Department Group'."""
        users: list[User] = []
        errors: list[str] = []

        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]

        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = re.split(r"[,;]", line)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))

        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid unique entries and duplicate entries (later occurrences)."""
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
        counts: dict[str, int] = {}
        for user in users:
            department = user.department.strip()
            counts[department] = counts.get(department, 0) + 1
        return counts
