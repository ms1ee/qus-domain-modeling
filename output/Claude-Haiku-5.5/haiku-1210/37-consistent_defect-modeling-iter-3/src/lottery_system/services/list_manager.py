"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re
from datetime import datetime

from lottery_system.models import User


DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Bin", "Technology Department"),
    ("Wang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Zhao Lei", "Technology Department"),
    ("Chen Qixian", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Zhou Min", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Feng Lei", "Product Department"),
    ("Jin Duo", "Cheng Ru Group"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Xu Ran", "Cheng Ru Group"),
    ("He Jing", "Cheng Ru Group"),
    ("Gao Yue", "Cheng Ru Group"),
    ("Lin Xiao", "Marketing Department"),
    ("Deng Hui", "Marketing Department"),
    ("Tang Yu", "Marketing Department"),
    ("Han Bo", "Marketing Department"),
    ("Cao Ming", "Marketing Department"),
    ("Xie Ning", "Operations Department"),
    ("Song Kai", "Operations Department"),
    ("Yuan Fang", "Operations Department"),
    ("Qian Jun", "Operations Department"),
    ("Peng Li", "Operations Department"),
]

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self) -> None:
        self.source: str | None = None
        self.load_mode: str | None = None
        self.file_path: str | None = None
        self.loaded_at: datetime | None = None

    def load_default_list(self):
        """Load the built-in team building list. Returns (users, errors)."""
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        self.source = "Built-in default team building list"
        self.load_mode = "default"
        self.file_path = None
        self.loaded_at = datetime.now()
        return users, []

    def load_custom_list(self, path):
        """Load a custom txt list. Returns (users, errors)."""
        users, errors = self._load_from_path(path)
        if users:
            self.source = f"Custom list: {path}"
            self.load_mode = "custom"
            self.file_path = path
            self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path):
        """Parse a txt file where each line is 'Name,Department' or 'Name;Department'.

        Returns (users, errors). Lines with format problems are reported as
        'Line N: Format Error ...' and excluded from users.
        """
        try:
            content = self._read_file(path)
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except OSError as exc:
            return [], [f"File Error: cannot read {path} ({exc})"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(content.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department' "
                    f"or 'Name;Department', got {line!r}"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    @staticmethod
    def _read_file(path: str) -> str:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk", errors="replace") as handle:
                return handle.read()

    def validate_users(self, users):
        """Split users into (valid_users, duplicates).

        The first occurrence of a name is kept as valid; later occurrences
        are reported as duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users):
        """Return a mapping of department name to member count."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
