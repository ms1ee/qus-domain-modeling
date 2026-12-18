"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from ..models import User

DEFAULT_PARTICIPANTS_TEXT = """\
# Built-in team building list. Format: Name,Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Fang,Technology Department
Sun Hao,Technology Department
Zhou Jie,Technology Department
Wu Lei,Technology Department
Li Bin,Product Department
Zhao Min,Product Department
Qian Ming,Product Department
Chen Xi,Product Department
Feng Yu,Product Department
Chen Qixian,Cheng Ru group
Jin Duo,Cheng Ru group
Ma Jiaqi,Cheng Ru group
Huang Rui,Cheng Ru group
Xu Nan,Cheng Ru group
Han Bo,Marketing Department
Tang Lu,Marketing Department
Shen Qian,Marketing Department
Lin Mei,Marketing Department
Gao Ying,Human Resources Department
Deng Hui,Human Resources Department
Xie Tao,Human Resources Department
Peng Jun,Finance Department
Cao Li,Finance Department
Lu Xin,Finance Department
Yuan Hong,Operations Department
Song Wei,Operations Department
Fu Gang,Operations Department
Dong Ya,Operations Department
"""

_SEPARATOR_PATTERN = re.compile(r"[,\t;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self) -> None:
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_PARTICIPANTS_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list (one 'Name,Department' per line)."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as file:
                lines = file.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error - Line {line_number}: '{line}' "
                    "(expected format: Name,Department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence) and duplicates."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of members in each department group."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
