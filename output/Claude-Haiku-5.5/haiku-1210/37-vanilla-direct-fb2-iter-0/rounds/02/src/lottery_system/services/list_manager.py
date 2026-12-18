"""Participant list loading, verification and group extraction."""
from __future__ import annotations

from lottery_system.models import User

DEFAULT_USER_RECORDS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Wei", "Technology Department"),
    ("Chen Qixian", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Liu Yang", "Product Department"),
    ("Zhao Min", "Product Department"),
    ("Jin Duo", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Feng Yu", "Cheng Ru Group"),
    ("Ye Shan", "Cheng Ru Group"),
    ("Bai Xue", "Cheng Ru Group"),
    ("Zhu Ling", "Operations Department"),
    ("He Jun", "Operations Department"),
    ("Gao Xin", "Operations Department"),
    ("Lin Mei", "Operations Department"),
    ("Xu Peng", "Marketing Department"),
    ("Han Bing", "Marketing Department"),
    ("Li Bin", "Marketing Department"),
    ("Song Yu", "Marketing Department"),
]


class ListManager:
    """Manages loading and verifying the participant list."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, dept) for name, dept in DEFAULT_USER_RECORDS]
        valid, dups = self.validate_users(users)
        errors = [self._duplicate_message(u) for u in dups]
        return valid, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list, verifying format and duplicates."""
        users, errors = self._load_from_path(path)
        valid, dups = self.validate_users(users)
        errors.extend(self._duplicate_message(u) for u in dups)
        return valid, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse lines of the form 'Name,Department Group'."""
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
            parts = [p.strip() for p in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Keep the first occurrence of each name; return the rest as duplicates."""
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

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group names mapped to their head counts."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info

    @staticmethod
    def _duplicate_message(user: User) -> str:
        return (
            f"Duplicate Name: '{user.name}' ({user.department}) already exists "
            "in the list and was skipped"
        )
