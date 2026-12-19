"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.data import DEFAULT_PARTICIPANTS
from lottery_system.models import User


class ListManager:
    """Loads participant lists from the built-in default or a custom txt file."""

    def __init__(self):
        self.load_mode: str | None = None
        self.file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        valid, duplicates = self.validate_users(users)
        errors = [self._duplicate_message(user) for user in duplicates]
        self.load_mode = "default"
        self.file_path = None
        self.is_valid = not errors
        return valid, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        valid, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_message(user) for user in duplicates)
        self.load_mode = "custom"
        self.file_path = path
        self.is_valid = bool(valid) and not errors
        return valid, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file where each line is 'Name,Department Group'.

        Returns the format-valid users (duplicates not yet removed) and
        the list of error messages for malformed lines or unreadable files.
        """
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_number, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (first occurrences, duplicate later occurrences) by name."""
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
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts

    @staticmethod
    def _duplicate_message(user: User) -> str:
        return (
            f"Duplicate Error: '{user.name}' ({user.department}) appears more than "
            "once and the extra entry was skipped"
        )
