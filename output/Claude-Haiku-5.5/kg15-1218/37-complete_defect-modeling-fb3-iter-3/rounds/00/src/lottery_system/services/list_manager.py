"""Participant list loading, validation and department group extraction."""

from __future__ import annotations

import os

from lottery_system.constants import normalize
from lottery_system.models import User


DEFAULT_PARTICIPANT_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Chen Qixian,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Jin Duo,Product Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Marketing Department",
    "Li Bin,Marketing Department",
    "Feng Yi,Marketing Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Liu Wei,Cheng Ru Group",
    "Gao Ming,Cheng Ru Group",
    "Xu Lin,Cheng Ru Group",
    "He Hua,Operations Department",
    "Lu Min,Operations Department",
    "Guo Qiang,Operations Department",
    "Tang Yan,Operations Department",
    "Han Xue,Finance Department",
    "Shen Jun,Finance Department",
    "Yang Fan,Finance Department",
    "Luo Ping,Finance Department",
]


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self):
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_PARTICIPANT_LINES)
        self.source_mode = "default"
        self.file_path = None
        self.is_valid = not errors
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        users, errors = self._load_from_path(path)
        self.source_mode = "custom"
        self.file_path = path
        self.is_valid = not errors and bool(users)
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file. Returns (users, errors)."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            text = self._read_text(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(text.splitlines())

    @staticmethod
    def _read_text(path: str) -> str:
        with open(path, "rb") as fh:
            raw = fh.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse 'Name,Department' lines. Line numbers are 1-based."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    f"(expected format: Name,Department Group)"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of a name is kept as valid; later occurrences
        with the same name are reported as duplicates.
        """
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
        if self.is_valid and duplicates:
            self.is_valid = False
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group -> number of people, in first-seen order."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
