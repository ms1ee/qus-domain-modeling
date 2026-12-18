"""Participant list loading, verification and group extraction."""
from __future__ import annotations

from lottery_system.constants import DEFAULT_PARTICIPANTS
from lottery_system.models import User


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self):
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.is_verified: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        self.source_mode = "default"
        self.file_path = None
        users = [User(name=name, department=dept) for name, dept in DEFAULT_PARTICIPANTS]
        self.is_verified = True
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        self.source_mode = "custom"
        self.file_path = str(path)
        self.is_verified = False
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse a txt file; returns well-formed users and format error messages."""
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File not found: {path}"]
        except OSError as exc:
            return [], [f"Cannot read file {path}: {exc}"]

        for line_number, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            parts = raw.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_number}: '{raw.strip()}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates). First occurrence is kept as valid."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group -> number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
