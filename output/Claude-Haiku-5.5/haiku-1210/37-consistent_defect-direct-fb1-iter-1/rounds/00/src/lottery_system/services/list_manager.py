"""Participant list loading, validation and group information."""

from __future__ import annotations

import os
import re

from lottery_system.models import User, normalize_group

# Built-in team building participant list: (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Xu Feng", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Zhu Lei", "Product Department"),
    ("Wu Jiu", "Operations Department"),
    ("Zheng Shi", "Operations Department"),
    ("Chen Qixian", "Cheng Ru group"),
    ("Jin Duo", "Cheng Ru group"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Li Bin", "Human Resources Department"),
    ("Liu Yang", "Finance Department"),
    ("Gao Hong", "Finance Department"),
    ("Lin Na", "Marketing Department"),
    ("Huang Mei", "Marketing Department"),
]

# Accepted separators between name and department (ASCII and full-width).
_SEPARATORS = re.compile(r"[,;\uff0c\uff1b]")


def _read_text(path: str) -> str:
    """Read a text file trying UTF-8 (with optional BOM) first, then GBK."""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            with open(path, "r", encoding=encoding) as handle:
                return handle.read()
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="gbk", errors="replace") as handle:
        return handle.read()


def _normalize_name(name: str) -> str:
    return " ".join(name.split()).casefold()


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building list and no errors."""
        return [User(name, dept) for name, dept in DEFAULT_USERS], []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group'."""
        if not isinstance(path, str) or not path.strip():
            return [], ["File Error: no file path provided."]
        path = path.strip()
        if not os.path.isfile(path):
            return [], [f"File Error: file '{path}' does not exist."]
        if not path.lower().endswith(".txt"):
            return [], ["File Error: only .txt files are supported."]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file into users, collecting format errors by line number."""
        try:
            text = _read_text(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _SEPARATORS.split(line, maxsplit=1)
            if len(parts) != 2:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department Group', got '{line}'"
                )
                continue
            name, dept = parts[0].strip(), parts[1].strip()
            if not name or not dept:
                errors.append(
                    f"Line {line_no}: Format Error - name or department group is empty in '{line}'"
                )
                continue
            users.append(User(name, dept))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence kept) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = _normalize_name(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to member count."""
        display: dict[str, str] = {}
        counts: dict[str, int] = {}
        for user in users:
            key = normalize_group(user.department)
            display.setdefault(key, user.department)
            counts[key] = counts.get(key, 0) + 1
        return {display[key]: counts[key] for key in counts}
