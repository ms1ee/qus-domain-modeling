"""Participant list loading, validation and department group extraction."""

import os
from datetime import datetime

from lottery_system.models import User


DEFAULT_LIST_TEXT = """\
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
Ma Jiaqi,Technology Department
Zhou Qi,Product Department
Li Bin,Product Department
Wu Hao,Product Department
Zheng Yu,Product Department
Chen Qixian,Marketing Department
Liu Yang,Marketing Department
Xu Ming,Marketing Department
Jin Duo,Finance Department
Hu Jun,Finance Department
Gao Lin,Finance Department
Wang Lei,Cheng Ru Group
Zhao Min,Cheng Ru Group
Sun Hao,Cheng Ru Group
Lin Xia,Cheng Ru Group
Tang Rui,Human Resources Department
He Ying,Human Resources Department
"""


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def __init__(self):
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.is_valid: bool = False
        self.loaded_at: datetime | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self._mark_loaded("default", None, users, errors)
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        users, errors = self._load_from_path(path)
        self._mark_loaded("custom", path, users, errors)
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            parts = raw.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_number}: '{raw.strip()}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def _mark_loaded(self, source_type, path, users, errors) -> None:
        self.source_type = source_type
        self.file_path = path
        self.is_valid = bool(users) and not errors
        self.loaded_at = datetime.now()

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of a name is kept as valid; later occurrences of
        the same name are reported as duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().lower()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to number of members."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
