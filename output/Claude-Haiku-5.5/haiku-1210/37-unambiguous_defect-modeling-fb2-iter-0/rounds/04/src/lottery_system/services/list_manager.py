"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system.models import User

DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Wang Hao", "Technology Department"),
    ("Zhao Lei", "Technology Department"),
    ("Sun Ming", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Zhou Yan", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("He Lin", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Xu Ran", "Cheng Ru Group"),
    ("Gao Jing", "Cheng Ru Group"),
    ("Lin Feng", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Zheng Qi", "Marketing Department"),
    ("Huang Mei", "Marketing Department"),
    ("Luo Jun", "Marketing Department"),
    ("Song Ya", "Human Resources Department"),
    ("Tang Hui", "Human Resources Department"),
    ("Han Bo", "Human Resources Department"),
    ("Feng Xin", "Human Resources Department"),
    ("Deng Ling", "Finance Department"),
    ("Cao Yu", "Finance Department"),
    ("Peng Jie", "Finance Department"),
    ("Yuan Ke", "Finance Department"),
]


class ListManager:
    """Loads, validates and summarizes participant lists.

    Custom txt file format: one participant per line, ``name,department``
    (a tab may also be used as separator). Blank lines and lines starting
    with ``#`` are ignored.
    """

    _SEPARATOR = re.compile(r"[,\t]")

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.status: str = "not_loaded"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users = [User(name=name, department=dept) for name, dept in DEFAULT_PARTICIPANTS]
        self.load_mode = "default"
        self.source_file_path = None
        self.status = "loaded"
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        users, errors = self._load_from_path(path)
        self.load_mode = "custom"
        self.source_file_path = path
        self.status = "loaded_with_errors" if errors else "loaded"
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file; return parsed users and error messages."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in self._SEPARATOR.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    "(expected 'name,department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into unique valid users and duplicate entries.

        The first occurrence of a name is kept as valid; later occurrences
        (case-insensitive name match) are returned as duplicates.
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

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to member count (sorted by name)."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
