"""Participant list loading, verification and group extraction."""

from __future__ import annotations

from lottery_system.data import DEFAULT_LIST_LINES
from lottery_system.models import User


class ListManager:
    """Loads participant lists and performs verification."""

    def __init__(self) -> None:
        self.users: list[User] = []
        self.load_mode: str = ""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES, source="built-in default list")
        self.users = users
        self.load_mode = "default"
        return list(users), errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list (one 'Name,Department' per line)."""
        users, errors = self._load_from_path(path)
        self.users = users
        self.load_mode = "custom"
        return list(users), errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        lines, error = self._read_lines(path)
        if error is not None:
            return [], [error]
        return self._parse_lines(lines, source=path)

    @staticmethod
    def _read_lines(path: str) -> tuple[list[str], str | None]:
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines(), None
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                reason = exc.strerror or str(exc)
                return [], f"File Error: cannot read '{path}': {reason}"
        return [], f"File Error: '{path}' is not a readable text file"

    @staticmethod
    def _parse_lines(lines: list[str], source: str) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {number} ({source}): '{line}' "
                    "- expected 'Name,Department'"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid users keeping first occurrence, duplicate entries)."""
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
        """Return department group name -> number of people, sorted by group name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
