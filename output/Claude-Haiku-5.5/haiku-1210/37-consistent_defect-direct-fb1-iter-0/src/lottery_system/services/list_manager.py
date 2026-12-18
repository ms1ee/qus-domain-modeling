"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system.models import User


DEFAULT_LIST_TEXT = """\
Li Bin,Technology Department
Chen Qixian,Product Department
Jin Duo,Cheng Ru Group
Ma Jiaqi,Marketing Department
Wang Yu,Cheng Ru Group
Zhao Lei,Cheng Ru Group
Sun Hao,Cheng Ru Group
Zhou Min,Cheng Ru Group
Liu Chang,Cheng Ru Group
Zhang San,Technology Department
Xu Ming,Technology Department
He Jing,Technology Department
Gao Yang,Technology Department
Lin Feng,Technology Department
Huang Wei,Product Department
Wu Qian,Product Department
Zheng Ya,Product Department
Luo Bo,Product Department
Song Tao,Product Department
Xie Lan,Marketing Department
Han Xue,Marketing Department
Tang Yi,Marketing Department
Feng Hui,Marketing Department
Deng Mei,HR Department
Cao Jun,HR Department
Peng Li,HR Department
Yuan Hong,Finance Department
Su Ning,Finance Department
Lu Tao,Finance Department
"""

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file where each line is 'Name,Department Group'."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]

        content = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    content = handle.read()
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return [], [f"File Error: cannot read file: {exc}"]

        if content is None:
            return [], ["File Error: unable to decode file (use UTF-8 or GBK)"]

        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse raw lines into users, collecting format errors by line number."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected format: Name,Department Group)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Remove duplicate names.

        Returns (valid_users, duplicates), where duplicates are the extra
        occurrences of names that already appeared earlier in the list.
        """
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
        """Return a mapping of department group name to number of people."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
