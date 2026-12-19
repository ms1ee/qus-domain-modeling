"""Participant list loading, validation and group extraction."""

from lottery_system.models import User


DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wei San", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Jiang Si", "Product Department"),
    ("Chen Qixian", "Cheng Ru group"),
    ("Jin Duo", "Cheng Ru group"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Han Liu", "Cheng Ru group"),
    ("Li Bin", "Operations Department"),
    ("Shen Wu", "Operations Department"),
    ("Sun Qi", "Marketing Department"),
    ("Zhou Ba", "Marketing Department"),
    ("Wu Jiu", "Finance Department"),
    ("Zheng Shi", "Finance Department"),
    ("Feng Yi", "HR Department"),
    ("Chu Er", "HR Department"),
    ("Yang Qi", "Design Department"),
    ("Zhu Ba", "Design Department"),
]


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building participant list."""
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group' (';' also accepted)."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse the file at path.

        Returns (valid users, error messages). Format errors are reported with
        the line number ("Format Error at Line N") and are excluded from users.
        """
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except (OSError, UnicodeDecodeError) as exc:
            reason = getattr(exc, "strerror", None) or str(exc)
            return [], [f"File Error: cannot read '{path}' ({reason})"]

        for line_number, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            if "," in line:
                parts = line.split(",", 1)
            elif ";" in line:
                parts = line.split(";", 1)
            else:
                parts = [line]

            if len(parts) != 2:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue

            name = parts[0].strip()
            department = parts[1].strip()
            if not name or not department:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    "(name and department group must not be empty)"
                )
                continue

            users.append(User(name, department))

        if not users and not errors:
            errors.append(f"Format Error: file '{path}' contains no participant data")

        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into (valid users, duplicates).

        The first occurrence of each name is valid; later occurrences are duplicates.
        """
        valid_users: list[User] = []
        duplicates: list[User] = []
        seen_names = set()
        for user in users:
            if user.name in seen_names:
                duplicates.append(user)
            else:
                seen_names.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group name to member count."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
