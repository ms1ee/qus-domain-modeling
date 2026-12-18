"""Participant list loading, validation and group information."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Iterable

from lottery_system.models import User


# Built-in default team building list. Format per line: Name,Department
DEFAULT_LIST_TEXT = """\
# Built-in team building list: Name,Department
Li Bin,Technology Department
Chen Qixian,Product Department
Jin Duo,Marketing Department
Ma Jiaqi,Finance Department
Cheng Yan,Cheng Ru Group
Zhang Wei,Technology Department
Wang Fang,Technology Department
Liu Yang,Technology Department
Chen Hao,Product Department
Zhao Lei,Product Department
Sun Ming,Product Department
Zhou Jing,Marketing Department
Wu Tao,Marketing Department
Zheng Xin,Marketing Department
Xu Ran,Finance Department
Hu Jun,Finance Department
Guo Mei,Operations Department
He Qiang,Operations Department
Lin Yu,Operations Department
Luo Hui,HR Department
Song Peng,HR Department
Tang Lan,Cheng Ru Group
Feng Yue,Cheng Ru Group
Han Bo,Cheng Ru Group
"""


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self) -> None:
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.loaded_at: datetime | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.source_mode = "default"
        self.file_path = None
        self.loaded_at = datetime.now()
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        users, errors = self._load_from_path(path)
        self.source_mode = "custom"
        self.file_path = path
        self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a line-based file (Name,Department per line)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines: Iterable[str]) -> tuple[list[User], list[str]]:
        """Parse lines into users; collect format errors naming the line."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.replace("\uff0c", ",").strip()
            if not text or text.startswith("#"):
                continue
            parts = [part.strip() for part in text.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department', got '{text}'"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is kept."""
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
        """Return a mapping of department group name to member count (sorted by name)."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
