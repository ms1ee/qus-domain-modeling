"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from ..models import User

DEFAULT_USER_DATA: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Zhang San", "Technology Department"),
    ("Wang Lei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Xu Ting", "Cheng Ru Group"),
    ("Gao Peng", "Cheng Ru Group"),
    ("Lin Xia", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Zhou Jie", "Marketing Department"),
    ("Wu Qing", "Marketing Department"),
    ("He Ming", "Finance Department"),
    ("Guo Fang", "Finance Department"),
    ("Luo Yan", "Human Resources Department"),
    ("Song Bo", "Human Resources Department"),
]

_SEPARATOR = re.compile(r"[,;]")


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building list and an empty error list."""
        return [User(name, department) for name, department in DEFAULT_USER_DATA], []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: "Name,Department Group" (or ';')."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse the file at ``path``.

        Returns the successfully parsed users and a list of error messages.
        Format errors name the offending line as "Line N".
        """
        try:
            lines = self._read_lines(path)
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except OSError as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _SEPARATOR.split(line, maxsplit=1)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    @staticmethod
    def _read_lines(path: str) -> list[str]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read().splitlines()

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is kept as valid; later occurrences
        with the same name are reported as duplicates.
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
        """Return a mapping of department name to number of people in it."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
