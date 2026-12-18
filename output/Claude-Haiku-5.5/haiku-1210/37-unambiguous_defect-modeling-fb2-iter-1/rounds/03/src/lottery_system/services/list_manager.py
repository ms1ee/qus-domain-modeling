"""Participant list loading, validation and group extraction."""
from __future__ import annotations

import os
import re

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
# Built-in team building list: Name,Department
Li Bin,Product Department
Chen Qixian,Technology Department
Jin Duo,Marketing Department
Ma Jiaqi,Human Resources
Wang Fang,Technology Department
Liu Yang,Technology Department
Zhang Wei,Technology Department
Zhao Lei,Technology Department
Sun Hao,Technology Department
Zhou Min,Product Department
Wu Tao,Product Department
Zheng Ping,Product Department
Xu Ming,Product Department
Hu Jun,Product Department
Guo Yan,Marketing Department
He Qiang,Marketing Department
Lin Na,Marketing Department
Gao Xin,Marketing Department
Luo Jing,Finance Department
Song Yu,Finance Department
Tang Hui,Finance Department
Han Bo,Finance Department
Feng Li,Human Resources
Deng Ya,Human Resources
Cheng Xi,Cheng Ru Group
Cheng Yu,Cheng Ru Group
Cheng Ming,Cheng Ru Group
Cheng Hao,Cheng Ru Group
Cheng Lan,Cheng Ru Group
Cheng Jie,Cheng Ru Group
Xie Ran,Cheng Ru Group
"""

_SPLIT_PATTERN = re.compile(r"[,\t|]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self) -> None:
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: Name,Department."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="gbk") as handle:
                    lines = handle.read().splitlines()
            except (UnicodeDecodeError, OSError) as exc:
                return [], [f"Read Error: cannot read file ({exc})"]
        except OSError as exc:
            return [], [f"Read Error: cannot read file ({exc})"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _SPLIT_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    f"(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicates (repeated names)."""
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
        """Return department -> number of members, sorted by department name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
