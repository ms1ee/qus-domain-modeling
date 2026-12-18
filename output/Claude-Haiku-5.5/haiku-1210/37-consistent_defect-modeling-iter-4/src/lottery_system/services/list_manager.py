"""Participant list loading, validation and group information."""
from __future__ import annotations

import re

from lottery_system.models import User, same_text

DEFAULT_PARTICIPANTS = [
    ("Li Bin", "Technology Department"),
    ("Chen Qixian", "Cheng Ru group"),
    ("Jin Duo", "Cheng Ru group"),
    ("Ma Jiaqi", "Product Department"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Marketing Department"),
    ("Sun Qi", "Marketing Department"),
    ("Zhou Ba", "Operations Department"),
    ("Wu Jiu", "Operations Department"),
    ("Zheng Shi", "Finance Department"),
    ("Feng Yi", "Finance Department"),
    ("Chen Er", "Human Resources Department"),
    ("Chu San", "Human Resources Department"),
    ("Wei Si", "Cheng Ru group"),
    ("Shen Wu", "Cheng Ru group"),
    ("Han Liu", "Cheng Ru group"),
    ("Yang Qi", "Product Department"),
    ("Zhu Ba", "Technology Department"),
    ("Qin Jiu", "Marketing Department"),
    ("Xu Shi", "Operations Department"),
]


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' or 'Name;Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse a txt file. Returns (valid users, format error messages)."""
        cleaned_path = str(path).strip().strip('"').strip("'")
        try:
            with open(cleaned_path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {cleaned_path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {cleaned_path}: {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in re.split(r"[;,]", line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence kept) and duplicate-name users."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = same_text(user.name)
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
