"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import os
import re

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San;Technology Department
Li Si;Technology Department
Wang Wu;Technology Department
Luo Tao;Technology Department
Zhao Liu;Product Department
Sun Qi;Product Department
Zhou Ba;Product Department
Song Ying;Product Department
Wu Jiu;Marketing Department
Zheng Shi;Marketing Department
Lin Mei;Marketing Department
Chen Yu;Human Resources Department
He Yan;Human Resources Department
Liu Hao;Finance Department
Gao Lei;Finance Department
Li Bin;Operations Department
Guo Jing;Operations Department
Ma Jiaqi;Cheng Ru Group
Chen Qixian;Cheng Ru Group
Jin Duo;Cheng Ru Group
Xu Ming;Cheng Ru Group
Hu Fei;Cheng Ru Group
"""

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list in 'Name,Department Group' or 'Name;Department Group' format."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse its lines into users and error messages."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse raw text lines into User objects, collecting format errors."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group' or 'Name;Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid unique users and duplicate entries (by name)."""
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
        """Return the number of people in each department group."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
