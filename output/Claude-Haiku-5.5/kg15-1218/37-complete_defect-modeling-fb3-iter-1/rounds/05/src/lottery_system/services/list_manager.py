"""Participant list loading, validation and group extraction."""

import os
from datetime import datetime

from lottery_system.models import User

DEFAULT_USERS_DATA: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Technology Department"),
    ("Qian Qi", "Product Department"),
    ("Sun Ba", "Product Department"),
    ("Zhou Jiu", "Product Department"),
    ("Wu Shi", "Product Department"),
    ("Chen Qixian", "Marketing Department"),
    ("Jin Duo", "Marketing Department"),
    ("Ma Jiaqi", "Finance Department"),
    ("Hu Jing", "Finance Department"),
    ("Li Bin", "Administration Department"),
    ("He Lei", "Administration Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Liu Yang", "Cheng Ru Group"),
    ("Sun Hao", "Cheng Ru Group"),
    ("Gao Wei", "Cheng Ru Group"),
    ("Lin Feng", "Human Resources Department"),
    ("Xu Ming", "Human Resources Department"),
]


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.loaded_at: datetime | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name=name, department=dept) for name, dept in DEFAULT_USERS_DATA]
        self.source_type = "default"
        self.file_path = None
        self.loaded_at = datetime.now()
        self.is_valid = True
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        self.source_type = "custom"
        self.file_path = path
        self.loaded_at = datetime.now()
        self.is_valid = not errors
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []

        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found -> {path}"]

        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: unable to read file ({exc})"]

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department Group', got '{line}'"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))

        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is kept."""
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
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
