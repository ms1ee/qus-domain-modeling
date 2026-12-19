"""Participant list loading, validation and group information."""
from __future__ import annotations

import os
from collections import Counter

from lottery_system.models import User


DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Zhang Wei", "Product Department"),
    ("Li Na", "Product Department"),
    ("Chen Qixian", "Product Department"),
    ("Wang Lei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Li Bin", "Technology Department"),
    ("Zhao Min", "Technology Department"),
    ("Sun Hao", "Technology Department"),
    ("Zhou Jie", "Marketing Department"),
    ("Ma Jiaqi", "Marketing Department"),
    ("Wu Tong", "Marketing Department"),
    ("Huang Fei", "Finance Department"),
    ("Xu Ming", "Finance Department"),
    ("Jin Duo", "Cheng Ru group"),
    ("Gao Yan", "Cheng Ru group"),
    ("Lin Xia", "Cheng Ru group"),
    ("He Kai", "Cheng Ru group"),
    ("Guo Ting", "Cheng Ru group"),
    ("Luo Qiang", "Human Resources Department"),
    ("Song Jing", "Human Resources Department"),
    ("Deng Hui", "Operations Department"),
    ("Tang Yu", "Operations Department"),
    ("Han Bo", "Operations Department"),
    ("Feng Lan", "Administration Department"),
]


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self) -> None:
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building list (users, errors)."""
        users = [User(name=name, department=dept) for name, dept in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: Name,Department."""
        cleaned = str(path).strip().strip('"').strip("'")
        if not cleaned.lower().endswith(".txt"):
            return [], [f"Format Error: only .txt files are supported (got '{cleaned}')"]
        return self._load_from_path(cleaned)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse a line-based file. Blank lines are ignored.

        Expected line format: Name,Department
        """
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            normalized = text.replace("\uff0c", ",")
            parts = [part.strip() for part in normalized.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    "(expected format: Name,Department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is valid; later occurrences
        with the same name are reported as duplicates.
        """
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
        """Return a mapping of department name to number of people (sorted by name)."""
        counter = Counter(user.department for user in users)
        return {dept: counter[dept] for dept in sorted(counter)}
