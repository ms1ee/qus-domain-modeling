"""Participant list loading, validation and group extraction."""

import os

from lottery_system.models import User

DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Technology Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", "Product Department"),
    ("Zheng Shi", "Product Department"),
    ("Chen Yi", "Marketing Department"),
    ("Liu Er", "Marketing Department"),
    ("Gao San", "Marketing Department"),
    ("Lin Si", "Marketing Department"),
    ("Xu Wu", "Cheng Ru group"),
    ("He Liu", "Cheng Ru group"),
    ("Guo Ba", "Cheng Ru group"),
    ("Ma Jiu", "Cheng Ru group"),
    ("Chen Qixian", "Operations Department"),
    ("Jin Duo", "Operations Department"),
    ("Ma Jiaqi", "Human Resources Department"),
    ("Li Bin", "Finance Department"),
]


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building participant list."""
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load participants from a custom txt file."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file where each line is 'Name,Department Group'.

        Returns the successfully parsed users and a list of error messages.
        """
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        if not path.lower().endswith(".txt"):
            return [], [f"File Error: only .txt files are supported: {path}"]

        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            text = text.replace("\uff0c", ",")  # full-width comma
            parts = [part.strip() for part in text.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {lineno}: '{text}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence per name) and duplicates."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to member count."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
