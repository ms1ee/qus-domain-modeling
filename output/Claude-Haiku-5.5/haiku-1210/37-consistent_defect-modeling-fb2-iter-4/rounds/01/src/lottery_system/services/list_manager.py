"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import os
import re

from lottery_system.models import User

# Built-in team building list: "Name;Department Group"
DEFAULT_LIST_LINES = [
    "Zhang San;Technology Department",
    "Li Si;Technology Department",
    "Wang Wu;Technology Department",
    "Li Bin;Technology Department",
    "Zhao Liu;Product Department",
    "Sun Qi;Product Department",
    "Zhou Ba;Product Department",
    "Ma Jiaqi;Product Department",
    "Wu Jiu;Marketing Department",
    "Zheng Shi;Marketing Department",
    "Feng Yi;Marketing Department",
    "Chen Qixian;Cheng Ru Group",
    "Jin Duo;Cheng Ru Group",
    "Chu Er;Cheng Ru Group",
    "Wei San;Cheng Ru Group",
    "Han Si;Human Resources Department",
    "Shen Wu;Human Resources Department",
    "Yang Liu;Finance Department",
    "Xu Qi;Finance Department",
    "Lu Ba;Finance Department",
]

# Accepts "Name,Department" or "Name;Department"
_LINE_PATTERN = re.compile(r"^\s*([^,;]+?)\s*[,;]\s*([^,;]+?)\s*$")


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.source_mode = "default"
        self.file_path = None
        self.is_valid = not errors
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        users, errors = self._load_from_path(path)
        self.source_mode = "custom"
        self.file_path = path
        self.is_valid = not errors
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it. Invalid lines are reported, not returned as users."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            match = _LINE_PATTERN.match(raw)
            if not match:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department Group' "
                    f"or 'Name;Department Group', got: {raw.strip()!r}"
                )
                continue
            name, department = match.group(1).strip(), match.group(2).strip()
            if not name or not department:
                errors.append(
                    f"Line {line_no}: Format Error - name or department is empty: {raw.strip()!r}"
                )
                continue
            users.append(User(name=name, department=department))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates). The first occurrence of a name is kept."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
