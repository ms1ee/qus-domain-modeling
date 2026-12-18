"""Participant list loading, validation and group extraction."""
from __future__ import annotations

from lottery_system.models import User


DEFAULT_LIST_TEXT = """\
Chen Qixian,Cheng Ru Group
Jin Duo,Cheng Ru Group
Ma Jiaqi,Cheng Ru Group
Feng Yi,Cheng Ru Group
Li Bin,Product Department
Wang Wu,Product Department
Jiang Si,Product Department
Zhang San,Technology Department
Li Si,Technology Department
Wei San,Technology Department
Zhao Liu,Marketing Department
Sun Qi,Marketing Department
Zhou Ba,Human Resources Department
Wu Jiu,Finance Department
Zheng Shi,Finance Department
Chu Er,Operations Department
"""


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.validation_status: str = "not_loaded"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.load_mode = "default"
        self.source_file_path = None
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list (each line: Name,Department Group)."""
        users, errors = self._load_from_path(path)
        self.load_mode = "custom"
        self.source_file_path = path
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence of each name) and duplicates."""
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
        """Return department group -> number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
