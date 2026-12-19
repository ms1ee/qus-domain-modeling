"""Participant list loading, verification and group extraction."""

import os

from lottery_system.models import User


# Built-in default team building list. Format: Name,Department
DEFAULT_LIST_TEXT = """\
Li Bin,Technology Department
Xu Jing,Technology Department
He Tao,Technology Department
Gao Ning,Technology Department
Lin Xiao,Technology Department
Chen Qixian,Operations Department
Han Bo,Operations Department
Feng Lei,Operations Department
Jin Duo,Marketing Department
Song Ya,Marketing Department
Tang Hui,Marketing Department
Ma Jiaqi,Administration Department
Yu Mei,Administration Department
Deng Chao,Administration Department
Wang Fang,Product Department
Zhang Wei,Product Department
Liu Yang,Product Department
Zhao Min,Product Department
Cheng Ru,Cheng Ru Group
Pan Jie,Cheng Ru Group
Qiu Ming,Cheng Ru Group
"""


class ListManager:
    """Loads, validates and analyses participant lists."""

    def load_default_list(self):
        """Load the built-in default list. Returns (users, errors)."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path):
        """Load a custom txt list from path. Returns (users, errors)."""
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Read a line-based txt file. Returns (users, errors)."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines):
        """Parse 'Name,Department' lines. Returns (users, errors)."""
        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            normalized = line.replace("\uff0c", ",")  # full-width comma
            parts = [part.strip() for part in normalized.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {lineno}: '{line}' (expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    @staticmethod
    def validate_users(users):
        """Remove duplicate names. Returns (valid_users, duplicates).

        The first occurrence of each name is kept in valid_users; later
        occurrences are returned in duplicates.
        """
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

    @staticmethod
    def get_group_info(users):
        """Return a mapping of department -> number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
