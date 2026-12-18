"""Participant list loading, validation and group statistics."""

import re

from lottery_system.models import User


DEFAULT_LIST_TEXT = """
Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Cheng Ru Group
Li Bin,Marketing Department
Zhang San,Technology Department
Li Si,Product Department
Wang Wu,Cheng Ru Group
Zhao Liu,Operations Department
Sun Qi,Finance Department
Zhou Ba,Cheng Ru Group
Wu Jiu,Human Resources Department
Zheng Shi,Technology Department
Feng Yi,Product Department
Chu Er,Marketing Department
Wei San,Operations Department
Jiang Si,Finance Department
Shen Wu,Cheng Ru Group
Han Liu,Technology Department
Yang Qi,Product Department
Zhu Ba,Customer Service Department
"""

_SEPARATOR_PATTERN = re.compile(r"[,;\uff0c\uff1b]")


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it. Invalid lines are reported, not loaded."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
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
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Remove duplicate names. Returns (valid_users, duplicates).

        The first occurrence of a name is kept; later occurrences are duplicates.
        """
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of people in each department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
