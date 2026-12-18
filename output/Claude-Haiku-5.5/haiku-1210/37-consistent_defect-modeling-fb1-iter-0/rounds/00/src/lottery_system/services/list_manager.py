"""Participant list loading, validation and group extraction."""

import re

from lottery_system.config import DEFAULT_PARTICIPANTS
from lottery_system.models import User, normalize_text

_LINE_PATTERN = re.compile(r"^\s*([^,;]+?)\s*[,;]\s*([^,;]+?)\s*$")


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self):
        self.load_mode = None
        self.source_file_path = None
        self.is_valid = False
        self.users: list[User] = []

    def commit(self, users) -> list[User]:
        """Accept validated users as the current participant list."""
        self.users = list(users)
        self.is_valid = True
        return list(self.users)

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        self.load_mode = "default"
        self.source_file_path = None
        self.commit(users)
        return list(users), []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Format error lines are excluded and reported."""
        users, errors = self._load_from_path(path)
        self.load_mode = "custom"
        self.source_file_path = path
        self.users = list(users)
        self.is_valid = False
        return list(users), errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse each line as 'Name,Department' or 'Name;Department'."""
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_number, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            match = _LINE_PATTERN.match(raw)
            if not match:
                errors.append(
                    f"Format Error at Line {line_number}: '{raw.strip()}' "
                    "(expected 'Name,Department' or 'Name;Department')"
                )
                continue
            users.append(User(match.group(1).strip(), match.group(2).strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence kept) and duplicate entries."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize_text(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict[str, int]:
        """Return a mapping of department group name to member count."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
