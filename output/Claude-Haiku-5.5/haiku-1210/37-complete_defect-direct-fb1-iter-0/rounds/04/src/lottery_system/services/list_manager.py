"""Participant list loading, verification and group extraction."""

from __future__ import annotations

import os
from collections import Counter

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
Chen Qixian,Technology Department
Zhao Liu,Product Department
Sun Qi,Product Department
Jin Duo,Product Department
Zhou Ba,Product Department
Wu Jiu,Cheng Ru Group
Zheng Shi,Cheng Ru Group
Feng Yi,Cheng Ru Group
Chen Er,Cheng Ru Group
Ma Jiaqi,Marketing Department
Liu Yang,Marketing Department
Gao Ming,Marketing Department
Lin Hao,Finance Department
Li Bin,Finance Department
He Xin,Finance Department
Luo Fei,Human Resources Department
Song Yu,Human Resources Department
"""


def _parse_lines(lines) -> tuple[list[User], list[str]]:
    """Parse 'Name,Department Group' lines into users and format errors."""
    users: list[User] = []
    errors: list[str] = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            errors.append(
                f"Line {line_no}: Format Error - expected 'Name,Department Group', got '{line}'"
            )
            continue
        users.append(User(name=parts[0], department=parts[1]))
    return users, errors


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return _parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it; returns parsed users and error messages."""
        path = path.strip().strip('"').strip("'")
        if not os.path.isfile(path):
            return [], [f"File Error: file not found '{path}'"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})"]
        return _parse_lines(lines)

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates).

        valid_users keeps the first occurrence of each name.
        duplicates contains every entry whose name appears more than once.
        """
        counts = Counter(u.name for u in users)
        duplicates = [u for u in users if counts[u.name] > 1]
        seen: set[str] = set()
        valid: list[User] = []
        for user in users:
            if user.name not in seen:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group -> number of people, in first-seen order."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
