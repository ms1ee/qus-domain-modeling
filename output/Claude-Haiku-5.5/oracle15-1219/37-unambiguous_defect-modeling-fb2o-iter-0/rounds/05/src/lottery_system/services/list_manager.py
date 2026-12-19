"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re
from typing import Iterable

from lottery_system.models import User

# Built-in default team building list: "name,department" per line.
DEFAULT_LIST_LINES = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Li Bin,Operations Department",
    "Zhang Wei,Technology Department",
    "Wang Fang,Product Department",
    "Liu Yang,Marketing Department",
    "Chen Hao,Cheng Ru Group",
    "Zhao Min,Cheng Ru Group",
    "Sun Lei,Technology Department",
    "Zhou Ting,Marketing Department",
    "Wu Jun,Operations Department",
    "Xu Ying,Product Department",
    "Hu Tao,Human Resources Department",
    "Guo Jing,Finance Department",
    "He Qiang,Cheng Ru Group",
]

_SEPARATOR_PATTERN = re.compile(r"[,\t]")


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default list."""
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file in 'name,department' line format and parse it."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                content = handle.read()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except UnicodeDecodeError as exc:
            return [], [f"File Error: file is not valid UTF-8 text ({exc})"]
        except OSError as exc:
            return [], [f"File Error: unable to read file ({exc})"]
        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines: Iterable[str]) -> tuple[list[User], list[str]]:
        """Parse lines of 'name,department' into users and format error messages."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = [p.strip() for p in _SEPARATOR_PATTERN.split(stripped)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{stripped}' "
                    "(expected 'name,department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence of each name) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
