"""Participant list loading, validation and group information."""

import os

from lottery_system.default_data import DEFAULT_LIST_LINES
from lottery_system.models import User

FORMAT_HINT = "expected 'Name,Department Group'"


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.status: str = "NOT_LOADED"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        valid, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_messages(duplicates))
        self.source_type = "DEFAULT"
        self.file_path = None
        self.status = "LOADED" if valid else "EMPTY"
        return valid, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        valid, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_messages(duplicates))
        self.source_type = "CUSTOM"
        self.file_path = path
        self.status = "LOADED" if valid else "EMPTY"
        return valid, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        content: str | None = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, encoding=encoding) as handle:
                    content = handle.read()
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return [], [f"File Error: cannot read '{path}' ({exc})."]
        if content is None:
            return [], [f"File Error: '{path}' is not a readable text file."]
        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            content = raw.strip()
            if not content:
                continue
            parts = content.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(f"Line {line_no}: Format Error - '{content}' ({FORMAT_HINT})")
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Keep the first occurrence of each name; later occurrences are duplicates."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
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

    @staticmethod
    def _duplicate_messages(duplicates: list[User]) -> list[str]:
        return [
            f"Duplicate Name - '{user.name}' ({user.department}) was ignored; "
            f"the first occurrence is kept."
            for user in duplicates
        ]
