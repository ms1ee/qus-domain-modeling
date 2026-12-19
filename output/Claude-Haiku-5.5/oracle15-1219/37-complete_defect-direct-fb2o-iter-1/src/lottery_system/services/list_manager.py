"""List loading, validation and group extraction."""

from __future__ import annotations

from collections import OrderedDict
from typing import Iterable

from lottery_system.models import User

DEFAULT_LIST_LINES: list[str] = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Operations Department",
    "Li Bin,Design Department",
    "Cheng Ru,Cheng Ru Group",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Cheng Ru Group",
    "Zhao Liu,Cheng Ru Group",
    "Sun Qi,Human Resources Department",
    "Zhou Ba,Finance Department",
    "Wu Jiu,Operations Department",
    "Zheng Shi,Design Department",
    "Feng Yi,Cheng Ru Group",
    "Chen Er,Finance Department",
    "Liu Ming,Technology Department",
    "Gao Yang,Product Department",
    "Lin Hao,Human Resources Department",
    "He Lei,Operations Department",
    "Guo Jing,Design Department",
]


class ListManager:
    """Loads participant lists from the built-in default or custom txt files."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        return self._finalize(users, errors)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        return self._finalize(users, errors)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a txt file ("Name,Department Group" per line) and parse it."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: Iterable[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def _finalize(
        self, users: list[User], errors: list[str]
    ) -> tuple[list[User], list[str]]:
        valid, duplicates = self.validate_users(users)
        errors = list(errors)
        for dup in duplicates:
            errors.append(
                f"Duplicate Entry: '{dup.name}' ({dup.department}) appears more "
                "than once and was ignored."
            )
        return valid, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (first occurrence of each name, repeated entries)."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group -> number of people."""
        info: OrderedDict[str, int] = OrderedDict()
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return dict(info)
