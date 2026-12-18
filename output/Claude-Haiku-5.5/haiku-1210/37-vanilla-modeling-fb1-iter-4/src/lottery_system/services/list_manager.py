"""Participant list loading, verification and group statistics."""

from __future__ import annotations

import os

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Chen Qixian,Technology Department",
    "Zhang San,Technology Department",
    "Wang Lei,Technology Department",
    "Liu Yang,Technology Department",
    "Li Bin,Product Department",
    "Zhao Min,Product Department",
    "Sun Hao,Product Department",
    "Jin Duo,Marketing Department",
    "Zhou Ning,Marketing Department",
    "Wu Fang,Marketing Department",
    "Ma Jiaqi,Operations Department",
    "He Jun,Operations Department",
    "Gao Yue,Operations Department",
    "Qin Hao,Cheng Ru Group",
    "Xu Tao,Cheng Ru Group",
    "Feng Lin,Cheng Ru Group",
    "Deng Yan,Cheng Ru Group",
    "Han Bing,Finance Department",
    "Tang Xue,Finance Department",
    "Xiao Qiang,Finance Department",
]


class ListManager:
    """Loads, verifies and summarises participant lists."""

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        self.load_mode = "default"
        self.source_file_path = None
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.is_valid = not errors and bool(users)
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        self.load_mode = "custom"
        self.source_file_path = str(path)
        users, errors = self._load_from_path(path)
        self.is_valid = not errors and bool(users)
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        if not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        try:
            lines = self._read_lines(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _read_lines(path) -> list[str]:
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError("unsupported text encoding (tried utf-8 and gbk)")

    @staticmethod
    def _parse_lines(lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            content = raw.strip()
            if not content:
                continue
            parts = content.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - '{content}' "
                    f"(expected format: Name,Department Group)"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). Later repeats of a name are duplicates."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
