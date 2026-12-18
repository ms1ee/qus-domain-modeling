"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
# Built-in team building list. Format: Name,Department
Zhang Wei,Technology Department
Li Na,Product Department
Wang Fang,Marketing Department
Liu Yang,Technology Department
Chen Qixian,Operations Department
Yang Ming,Product Department
Zhao Lei,Finance Department
Huang Mei,Human Resources
Zhou Jun,Cheng Ru Group
Wu Hao,Cheng Ru Group
Xu Ting,Technology Department
Sun Peng,Product Department
Ma Jiaqi,Marketing Department
Hu Qiang,Operations Department
Guo Yan,Finance Department
Lin Feng,Cheng Ru Group
He Xin,Human Resources
Gao Yue,Technology Department
Luo Jie,Product Department
Zheng Hui,Cheng Ru Group
Liang Jing,Marketing Department
Song Tao,Operations Department
Tang Yi,Finance Department
Han Bo,Technology Department
Feng Lan,Cheng Ru Group
Cao Yu,Product Department
Deng Ke,Human Resources
Jin Duo,Operations Department
Li Bin,Technology Department
Xiao Ran,Marketing Department
Peng Hao,Cheng Ru Group
"""

_FIELD_SPLIT = re.compile(r"[,\t]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self) -> None:
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it into users and format errors."""
        lines = None
        last_error: Exception | None = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    lines = handle.read().splitlines()
                break
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
            except OSError as exc:
                reason = exc.strerror or str(exc)
                return [], [f"File Error: cannot read '{path}' ({reason})"]
        if lines is None:
            reason = str(last_error) if last_error else "unknown encoding"
            return [], [f"File Error: cannot decode '{path}' ({reason})"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse line-based 'Name,Department' records."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = [part.strip() for part in _FIELD_SPLIT.split(stripped)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - '{stripped}' "
                    f"(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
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
        """Return a mapping of department name to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
