"""Participant list loading, validation and group information."""

import re

from lottery_system.models import User

DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Li Bin", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Lin Mei", "Product Department"),
    ("Wu Jiu", "Marketing Department"),
    ("Zheng Shi", "Marketing Department"),
    ("Xu Lei", "Marketing Department"),
    ("Jin Duo", "Operations Department"),
    ("Chen Qixian", "Operations Department"),
    ("Hu Tao", "Operations Department"),
    ("Ma Jiaqi", "Finance Department"),
    ("He Fang", "Finance Department"),
    ("Cheng Ru", "Cheng Ru group"),
    ("Liu Yang", "Cheng Ru group"),
    ("Gao Ming", "Cheng Ru group"),
    ("Guo Jing", "Cheng Ru group"),
]

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self):
        """Return the built-in default participant list and an empty error list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path):
        """Load a custom txt participant list. Returns (users, format errors)."""
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Parse a txt file where each line is 'Name,Department Group' (or ';')."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})"]

        users = []
        errors = []
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users):
        """Split users into (valid unique users, duplicate entries).

        The first occurrence of a name is kept as valid; later occurrences
        are reported as duplicates.
        """
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a mapping of department group name to number of people."""
        counts = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
