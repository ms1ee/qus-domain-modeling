"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os

from lottery_system.models import User, normalize

DEFAULT_LIST_TEXT = """\
Chen Qixian,Technology Department
Jin Duo,Product Department
Li Bin,Operations Department
Ma Jiaqi,Cheng Ru Group
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Fang,Technology Department
Xu Ming,Technology Department
Sun Hao,Product Department
Zhou Jing,Product Department
Wu Lei,Product Department
Zheng Xin,Product Department
Feng Tao,Operations Department
Chen Yu,Operations Department
Han Mei,Operations Department
Gao Peng,Operations Department
Lin Jie,Marketing Department
Huang Ting,Marketing Department
Luo Qiang,Marketing Department
Song Yan,Human Resources Department
Tang Hui,Human Resources Department
Xie Rong,Finance Department
Deng Bo,Finance Department
Cheng Lan,Cheng Ru Group
Yuan Kai,Cheng Ru Group
Shen Ye,Cheng Ru Group
Lu Hao,Cheng Ru Group
"""


class ListManager:
    """Loads and validates participant lists in 'Name,Department' line format."""

    def __init__(self) -> None:
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded from the given path."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it. Each non-empty line: 'Name,Department'."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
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
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department', got '{line}'"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid entries (first occurrence kept) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
