"""Participant list loading, validation and group extraction."""

import os

from lottery_system.default_data import DEFAULT_USERS
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    SEPARATORS = (",", "\t")

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom .txt list file.

        Each non-empty line must be: Name,Department (tab also accepted).
        """
        if not isinstance(path, str) or not path.strip():
            return [], ["File Error: no file path provided."]
        path = path.strip().strip('"').strip("'")
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        if not path.lower().endswith(".txt"):
            return [], ["File Error: only .txt files are supported."]
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Parse the given file into users and format error messages."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            user, error = self._parse_line(text, line_no)
            if error:
                errors.append(error)
            else:
                users.append(user)
        return users, errors

    def _parse_line(self, text: str, line_no: int) -> tuple[User | None, str | None]:
        separator = next((sep for sep in self.SEPARATORS if sep in text), None)
        if separator is None:
            return None, (
                f"Format Error at Line {line_no}: '{text}' "
                "(expected 'Name,Department')"
            )
        parts = [part.strip() for part in text.split(separator)]
        if len(parts) != 2 or not all(parts):
            return None, (
                f"Format Error at Line {line_no}: '{text}' "
                "(expected exactly two non-empty fields: 'Name,Department')"
            )
        return User(parts[0], parts[1]), None

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicates (repeats by name)."""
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

    def get_group_info(self, users) -> dict:
        """Return a mapping of department name to number of people in it."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
