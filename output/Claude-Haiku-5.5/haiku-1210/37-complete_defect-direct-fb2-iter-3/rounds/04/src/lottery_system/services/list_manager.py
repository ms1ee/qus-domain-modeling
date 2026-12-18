"""Participant list loading, validation and group extraction."""

import os

from ..models import User

DEFAULT_LIST_LINES = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Li Bin,Marketing Department",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Cheng Ru Group",
    "Zhao Liu,Finance Department",
    "Sun Qi,Human Resources Department",
    "Zhou Ba,Operations Department",
    "Wu Jiu,Cheng Ru Group",
    "Zheng Shi,Technology Department",
    "Feng Yi,Product Department",
    "Chen Er,Marketing Department",
    "Chu San,Finance Department",
    "Wei Si,Cheng Ru Group",
    "Jiang Wu,Operations Department",
    "Shen Liu,Human Resources Department",
    "Han Qi,Technology Department",
    "Yang Ba,Product Department",
    "Zhu Jiu,Cheng Ru Group",
    "Qin Shi,Marketing Department",
    "You Yi,Finance Department",
    "Xu Er,Operations Department",
]


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a txt file in 'Name,Department Group' format."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {number}: '{raw}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is kept."""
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

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
