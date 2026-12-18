import os

from lottery_system.models import User


DEFAULT_USERS_DATA = [
    ("Li Bin", "Administration Department"),
    ("Chen Qixian", "Cheng Ru Group"),
    ("Jin Duo", "Technology Department"),
    ("Ma Jiaqi", "Product Department"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Product Department"),
    ("Wang Wu", "Marketing Department"),
    ("Zhao Liu", "Finance Department"),
    ("Sun Qi", "Cheng Ru Group"),
    ("Zhou Ba", "Cheng Ru Group"),
    ("Wu Jiu", "Human Resources Department"),
    ("Zheng Shi", "Marketing Department"),
    ("Feng Yi", "Technology Department"),
    ("Chu Er", "Finance Department"),
    ("Wei San", "Product Department"),
    ("Shen Si", "Human Resources Department"),
    ("Han Wu", "Cheng Ru Group"),
    ("Yang Liu", "Administration Department"),
    ("Zhu Qi", "Technology Department"),
    ("Qin Ba", "Marketing Department"),
]


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_USERS_DATA]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        if not os.path.isfile(path):
            return [], [f"File not found: '{path}'"]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except OSError as exc:
            return [], [f"Cannot read file '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            parts = [part.strip() for part in stripped.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{stripped}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Names appearing more than once are invalid: all their occurrences are
        reported as duplicates and excluded from the valid list."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.name] = counts.get(user.name, 0) + 1

        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if counts[user.name] > 1:
                duplicates.append(user)
            else:
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
