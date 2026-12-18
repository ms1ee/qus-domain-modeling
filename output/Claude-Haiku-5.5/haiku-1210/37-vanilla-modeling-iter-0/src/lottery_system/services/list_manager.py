"""Participant list loading, validation and group extraction."""

import os

from lottery_system.models import User, normalize

DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Wei", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Chen Hao", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Lei", "Product Department"),
    ("Zhou Jie", "Product Department"),
    ("Wu Qiang", "Product Department"),
    ("Zheng Xin", "Product Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Qian Ming", "Cheng Ru Group"),
    ("Feng Yue", "Cheng Ru Group"),
    ("Chu Hang", "Cheng Ru Group"),
    ("Lu Shuang", "Cheng Ru Group"),
    ("Ma Jiaqi", "Marketing Department"),
    ("Gao Yan", "Marketing Department"),
    ("Xu Tao", "Marketing Department"),
    ("Han Bing", "Marketing Department"),
    ("Tang Lin", "Marketing Department"),
    ("Chen Qixian", "Operations Department"),
    ("Jin Duo", "Operations Department"),
    ("Shen Yi", "Operations Department"),
    ("Yuan Hui", "Operations Department"),
    ("Deng Chao", "Operations Department"),
    ("Li Bin", "Human Resources Department"),
    ("Song Ya", "Human Resources Department"),
    ("Pan Jun", "Human Resources Department"),
    ("Fu Rong", "Human Resources Department"),
    ("Cai Wen", "Human Resources Department"),
]


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building participant list."""
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list, returning valid users and all detected issues.

        Duplicate names are removed from the returned user list and reported
        as errors. Format errors are reported and the offending lines are skipped.
        """
        users, errors = self._load_from_path(path)
        valid_users, duplicates = self.validate_users(users)
        for dup in duplicates:
            errors.append(
                f"Duplicate Entry: '{dup.name}' ({dup.department}) already exists "
                f"in the list and was removed"
            )
        return valid_users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse a txt file where each line is 'Name,Department Group'."""
        users: list[User] = []
        errors: list[str] = []

        clean_path = str(path or "").strip().strip('"').strip("'")
        if not clean_path or not os.path.isfile(clean_path):
            return [], [f"File Error: file not found: '{clean_path}'"]

        try:
            with open(clean_path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{clean_path}': {exc}"]

        for line_number, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))

        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        valid_users: list[User] = []
        duplicates: list[User] = []
        seen_names: set[str] = set()
        for user in users:
            key = normalize(user.name)
            if key in seen_names:
                duplicates.append(user)
            else:
                seen_names.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department name to number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
