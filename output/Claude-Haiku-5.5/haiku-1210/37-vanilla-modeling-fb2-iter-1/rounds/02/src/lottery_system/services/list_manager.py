"""Participant list loading, validation and group information."""

from __future__ import annotations

from lottery_system.defaults import DEFAULT_PARTICIPANTS
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users = [User(name, dept) for name, dept in DEFAULT_PARTICIPANTS]
        valid, duplicates = self.validate_users(users)
        errors = self._duplicate_errors(duplicates)
        return valid, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load and validate a custom txt list ("Name,Department Group" per line).

        Returns the valid users (format-correct, first occurrence of each name)
        and all detected error messages. The caller decides whether to keep the
        valid data or terminate the upload.
        """
        users, errors = self._load_from_path(path)
        valid, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_errors(duplicates))
        return valid, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse the file, returning parsed users and format error messages."""
        users: list[User] = []
        errors: list[str] = []
        clean_path = path.strip().strip('"').strip("'")
        try:
            with open(clean_path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {clean_path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{clean_path}': {exc}"]

        for line_number, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = text.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_number}: '{text}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicate entries."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group names mapped to their member counts."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))

    @staticmethod
    def _duplicate_errors(duplicates: list[User]) -> list[str]:
        return [
            f"Duplicate Error: '{user.name}' ({user.department}) appears more "
            f"than once and was ignored."
            for user in duplicates
        ]
