"""Participant list loading, verification and group extraction."""

from __future__ import annotations

from typing import Iterable

from lottery_system.constants import normalize
from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Li Bin,Product Department
Chen Qixian,Operations Department
Jin Duo,Marketing Department
Ma Jiaqi,Cheng Ru Group
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
Zhao Liu,Product Department
Sun Qi,Product Department
Zhou Ba,Cheng Ru Group
Wu Jiu,Cheng Ru Group
Zheng Shi,Cheng Ru Group
Feng Yi,Human Resources Department
Chen Er,Human Resources Department
Chu San,Finance Department
Wei Si,Finance Department
Jiang Wu,Operations Department
Shen Liu,Marketing Department
Han Qi,Design Department
Yang Ba,Design Department
"""


def _parse_lines(lines: Iterable[str]) -> tuple[list[User], list[str]]:
    """Parse 'Name,Department Group' lines into users and format error messages."""
    users: list[User] = []
    errors: list[str] = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        parts = line.replace("\uff0c", ",").split(",")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            errors.append(
                f"Format Error at Line {lineno}: '{line}' "
                "(expected 'Name,Department Group')"
            )
            continue
        users.append(User(name=parts[0].strip(), department=parts[1].strip()))
    return users, errors


def _read_lines(path: str) -> list[str]:
    """Read a text file trying UTF-8 first and GBK as a fallback."""
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read().splitlines()
    except UnicodeDecodeError:
        with open(path, "r", encoding="gbk") as handle:
            return handle.read().splitlines()


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return _parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read and parse a txt file. Returns valid users and error messages."""
        try:
            lines = _read_lines(str(path))
        except UnicodeDecodeError:
            return [], [f"File Error: '{path}' could not be decoded as UTF-8 or GBK."]
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return _parse_lines(lines)

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into unique valid users and duplicate entries (later repeats)."""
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

    def get_group_info(self, users) -> dict[str, int]:
        """Return the number of people per department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
