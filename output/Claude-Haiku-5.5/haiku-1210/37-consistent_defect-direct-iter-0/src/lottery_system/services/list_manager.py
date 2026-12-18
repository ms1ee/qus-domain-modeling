"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system.models import User


_SEPARATOR_RE = re.compile(r"[,;\uff0c]")  # comma, semicolon, full-width comma

DEFAULT_USER_LINES = [
    "Li Bin;Technology Department",
    "Zhang San;Technology Department",
    "Wang Fang;Technology Department",
    "Liu Yang;Technology Department",
    "Chen Qixian;Cheng Ru group",
    "Jin Duo;Cheng Ru group",
    "Zheng Xin;Cheng Ru group",
    "He Qing;Cheng Ru group",
    "Gao Yuan;Cheng Ru group",
    "Xu Ning;Cheng Ru group",
    "Zhao Lei;Product Department",
    "Sun Ming;Product Department",
    "Zhou Jing;Product Department",
    "Wu Hao;Product Department",
    "Ma Jiaqi;Marketing Department",
    "Lin Feng;Marketing Department",
    "Luo Mei;Marketing Department",
    "Tang Bo;Marketing Department",
    "Song Yu;Human Resources Department",
    "Han Xue;Human Resources Department",
    "Feng Jun;Finance Department",
    "Deng Hui;Finance Department",
    "Cao Lan;Finance Department",
    "Peng Tao;Administration Department",
    "Yuan Hao;Administration Department",
]


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_USER_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            return [], ["File Error: file is not valid UTF-8 text"]
        except OSError as exc:
            return [], [f"File Error: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in _SEPARATOR_RE.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid users with first occurrences kept, duplicate entries)."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
