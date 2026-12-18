"""Participant list loading, verification and group summarisation."""

from __future__ import annotations

from lottery_system.models import User

DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Hua", "Technology Department"),
    ("Wang Lei", "Technology Department"),
    ("Jin Duo", "Technology Department"),
    ("Chen Qixian", "Product Department"),
    ("Liu Yang", "Product Department"),
    ("Zhao Min", "Product Department"),
    ("Li Bin", "Marketing Department"),
    ("Sun Hao", "Marketing Department"),
    ("Zhou Ting", "Marketing Department"),
    ("Wu Qing", "Finance Department"),
    ("Qian Jun", "Finance Department"),
    ("Zheng Xin", "HR Department"),
    ("Feng Yu", "HR Department"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Xu Ran", "Cheng Ru group"),
    ("Han Bo", "Cheng Ru group"),
    ("Gao Yan", "Cheng Ru group"),
]


class ListManager:
    """Loads and verifies participant lists."""

    SEPARATOR = ","

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building participant list and no errors."""
        users = [User(name=name, department=dept) for name, dept in DEFAULT_PARTICIPANTS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file into users; returns (users, errors).

        Lines that do not match the 'Name,Department' format are reported as
        'Format Error at Line N' and skipped. Blank lines are ignored.
        """
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(self.SEPARATOR)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{raw.strip()}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name (case-insensitive) is valid; later
        occurrences are reported as duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to headcount."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
