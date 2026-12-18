"""Participant list loading, validation and group extraction."""

import os

from lottery_system.config import DEFAULT_LIST_LINES
from lottery_system.models import User

FORMAT_HINT = "expected 'Name,Department Group'"


class ListManager:
    """Manages loading and verifying participant lists."""

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.load_mode = "default"
        self.source_file_path = None
        self.is_valid = not errors
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        self.load_mode = "custom"
        self.source_file_path = path
        users, errors = self._load_from_path(path)
        self.is_valid = not errors
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        lines = self._read_lines(path)
        if isinstance(lines, str):
            return [], [f"File Error: cannot read '{path}': {lines}"]
        return self._parse_lines(lines)

    @staticmethod
    def _read_lines(path: str) -> list[str] | str:
        """Read file lines trying UTF-8 first, then GBK. Returns error text on failure."""
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as fh:
                    return fh.read().splitlines()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return str(exc)
        return "unsupported file encoding"

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(f"Format Error at Line {line_no}: '{line}' ({FORMAT_HINT})")
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.casefold()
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
        return dict(sorted(counts.items()))
