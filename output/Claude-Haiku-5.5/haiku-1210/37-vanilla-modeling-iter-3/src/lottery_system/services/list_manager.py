"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.models import User, normalize
from lottery_system.services.default_data import DEFAULT_PARTICIPANTS


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.validation_status: str = "not_validated"
        self.upload_terminated: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        self.load_mode = "default"
        self.source_file_path = None
        self.upload_terminated = False
        users = [User(name, department) for name, department in DEFAULT_PARTICIPANTS]
        self.validation_status = "valid"
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        self.load_mode = "custom"
        self.source_file_path = path
        self.upload_terminated = False
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file. Returns valid users and error messages for bad lines."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except OSError as exc:
            self.validation_status = "file_error"
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_number}: Format Error - expected 'Name,Department Group', got '{line}'"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))

        self.validation_status = "format_checked" if not errors else "format_errors"
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into first occurrences (valid) and repeated names (duplicates)."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        self.validation_status = "duplicates_found" if duplicates else "valid"
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to member count (sorted by name)."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
