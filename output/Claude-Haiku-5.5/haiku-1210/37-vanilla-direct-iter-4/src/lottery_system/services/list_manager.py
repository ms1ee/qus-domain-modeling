"""Participant list loading, verification and group statistics."""

from __future__ import annotations

from lottery_system.default_data import DEFAULT_USER_LINES
from lottery_system.models import User, normalize


def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
    """Parse "Name,Department" lines. Returns (users, errors)."""
    users: list[User] = []
    errors: list[str] = []
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split(",")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            errors.append(
                f"Line {lineno}: Format Error - '{line}' "
                f"(expected 'Name,Department Group')"
            )
            continue
        users.append(User(name=parts[0].strip(), department=parts[1].strip()))
    return users, errors


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        return _parse_lines(DEFAULT_USER_LINES)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list (each line: Name,Department Group)."""
        path_str = str(path).strip()
        if not path_str.lower().endswith(".txt"):
            return [], [f"File Error: '{path_str}' is not a .txt file"]
        return self._load_from_path(path_str)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a file and parse its lines. Returns (users, errors)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: '{path}'"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return _parse_lines(lines)

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is valid; later occurrences
        with the same name are reported as duplicates.
        """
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
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to headcount."""
        display_names: dict[str, str] = {}
        counts: dict[str, int] = {}
        for user in users:
            key = normalize(user.department)
            display = display_names.setdefault(key, user.department)
            counts[display] = counts.get(display, 0) + 1
        return counts
