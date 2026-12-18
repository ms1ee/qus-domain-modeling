"""Participant list loading, validation and group information."""

from lottery_system.models import User


# Built-in default team building list: (name, department)
_DEFAULT_USER_DATA = [
    ("Zhang Wei", "Technology Department"),
    ("Li Na", "Technology Department"),
    ("Wang Qiang", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Zhao Min", "Technology Department"),
    ("Li Bin", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Zhou Jing", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Xu Lei", "Product Department"),
    ("Gao Ming", "Cheng Ru Group"),
    ("Lin Fang", "Cheng Ru Group"),
    ("Ma Yuan", "Cheng Ru Group"),
    ("Tang Hui", "Cheng Ru Group"),
    ("Ye Chen", "Cheng Ru Group"),
    ("Chen Qixian", "Marketing Department"),
    ("Han Mei", "Marketing Department"),
    ("Shi Jun", "Marketing Department"),
    ("Deng Xue", "Marketing Department"),
    ("Jin Duo", "Operations Department"),
    ("Qian Hong", "Operations Department"),
    ("Lu Kai", "Operations Department"),
    ("Fu Rui", "Operations Department"),
    ("Ma Jiaqi", "Finance Department"),
    ("Song Ling", "Finance Department"),
    ("Yu Tong", "Finance Department"),
    ("Cao Bin", "Finance Department"),
]


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self):
        """Return the built-in default list as (users, errors)."""
        users = [User(name, dept) for name, dept in _DEFAULT_USER_DATA]
        return users, []

    def load_custom_list(self, path):
        """Load a custom txt list. Each line: 'Name,Department'.

        Returns (users, errors). Malformed lines are reported in errors and
        excluded from users.
        """
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Parse a line-based txt file into (users, errors)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users = []
        errors = []
        for line_number, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    f"(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users):
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is kept as valid; later
        occurrences of the same name are returned as duplicates.
        """
        valid_users = []
        duplicates = []
        seen_names = set()
        for user in users:
            if user.name in seen_names:
                duplicates.append(user)
            else:
                seen_names.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a dict mapping department name to its member count."""
        info = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
