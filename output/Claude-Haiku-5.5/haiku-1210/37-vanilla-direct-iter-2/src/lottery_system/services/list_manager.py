"""Participant list loading, validation and group statistics."""

from __future__ import annotations

import os

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Zhang San,Technology Department",
    "Li Bin,Technology Department",
    "Wu Tao,Technology Department",
    "He Jun,Technology Department",
    "Gao Yang,Technology Department",
    "Zhao Lei,Product Department",
    "Qian Wei,Product Department",
    "Feng Jie,Product Department",
    "Xu Ying,Product Department",
    "Cheng Ru,Cheng Ru Group",
    "Wang Yu,Cheng Ru Group",
    "Liu Chang,Cheng Ru Group",
    "Sun Hao,Cheng Ru Group",
    "Zhou Min,Cheng Ru Group",
    "Chen Qixian,Marketing Department",
    "Lin Na,Marketing Department",
    "Tang Yan,Marketing Department",
    "Han Bo,Marketing Department",
    "Jin Duo,Operations Department",
    "Ma Jiaqi,Operations Department",
    "Song Ke,Operations Department",
    "Shen Lu,Operations Department",
]


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file where each line is 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.replace("\uff0c", ",").split(",")]
            if len(parts) != 2 or not all(parts):
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates.

        Duplicates are the later occurrences of a name that already appeared.
        Name comparison is case-insensitive.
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
        """Return a mapping of department group to number of people."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
