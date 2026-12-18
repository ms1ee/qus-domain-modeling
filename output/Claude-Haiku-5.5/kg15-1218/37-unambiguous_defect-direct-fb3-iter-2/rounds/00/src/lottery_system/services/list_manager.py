"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.models import User

# Built-in default team building list: (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    # Technology Department
    ("Li Bin", "Technology Department"),
    ("Zhang Wei", "Technology Department"),
    ("Liu Tao", "Technology Department"),
    ("Wu Jing", "Technology Department"),
    ("Xu Ming", "Technology Department"),
    ("Hu Yan", "Technology Department"),
    ("Guo Peng", "Technology Department"),
    ("Lin Xiao", "Technology Department"),
    # Product Department
    ("He Lei", "Product Department"),
    ("Gao Yue", "Product Department"),
    ("Luo Qiang", "Product Department"),
    ("Song Ting", "Product Department"),
    ("Tang Hao", "Product Department"),
    ("Deng Mei", "Product Department"),
    # Cheng Ru Group
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Wang Hao", "Cheng Ru Group"),
    ("Liu Yan", "Cheng Ru Group"),
    ("Zhou Ning", "Cheng Ru Group"),
    ("Sun Lei", "Cheng Ru Group"),
    ("Zhao Min", "Cheng Ru Group"),
    # Operations Department
    ("Chen Qixian", "Operations Department"),
    ("Feng Rui", "Operations Department"),
    ("Han Bo", "Operations Department"),
    ("Qian Fang", "Operations Department"),
    ("Shen Jie", "Operations Department"),
    # Marketing Department
    ("Jin Duo", "Marketing Department"),
    ("Yuan Qing", "Marketing Department"),
    ("Cao Lin", "Marketing Department"),
    ("Peng Yu", "Marketing Department"),
    # Finance Department
    ("Xie Hong", "Finance Department"),
    ("Fan Chao", "Finance Department"),
    ("Dai Ying", "Finance Department"),
    # HR Department
    ("Pan Li", "HR Department"),
    ("Jiang Hua", "HR Department"),
]

_SPLIT_PATTERN = re.compile(r"[,\t]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each non-empty line must be 'Name,Department'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})"]

        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in _SPLIT_PATTERN.split(text)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department', got '{text}'"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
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
        return dict(sorted(counts.items()))
