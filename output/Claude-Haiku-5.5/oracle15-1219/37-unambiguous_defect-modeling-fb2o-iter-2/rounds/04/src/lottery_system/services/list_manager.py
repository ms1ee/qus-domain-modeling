"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import datetime
import os
import re

from ..default_data import DEFAULT_LIST_TEXT
from ..models import User

_SEPARATOR_PATTERN = re.compile(r"[,\t]")


class ListManager:
    """Manages the participant list.

    Line format for custom txt files: ``Name,Department``
    (a tab is also accepted as separator). Blank lines and lines starting
    with ``#`` are ignored.
    """

    def __init__(self):
        self.users: list[User] = []
        self.source: str = ""
        self.load_mode: str = ""
        self.loaded_at: datetime.datetime | None = None
        self.is_valid: bool = False

    # ------------------------------------------------------------------ loading
    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Parse the built-in default list. Does not commit the list."""
        entries, errors = self._parse_text(DEFAULT_LIST_TEXT)
        return self._finalize(entries, errors)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Parse a custom txt list from the given path. Does not commit the list."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file '{path}' was not found."]
        try:
            text = self._read_text(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        entries, errors = self._parse_text(text)
        return self._finalize(entries, errors)

    @staticmethod
    def _read_text(path: str) -> str:
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def _parse_text(self, text: str) -> tuple[list[tuple[int, User]], list[str]]:
        entries: list[tuple[int, User]] = []
        errors: list[str] = []
        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {lineno}: '{line}' "
                    f"(expected 'Name,Department')"
                )
                continue
            entries.append((lineno, User(name=parts[0], department=parts[1])))
        return entries, errors

    def _finalize(
        self, entries: list[tuple[int, User]], errors: list[str]
    ) -> tuple[list[User], list[str]]:
        users = [user for _, user in entries]
        valid_users, duplicates = self.validate_users(users)
        duplicate_ids = {id(user) for user in duplicates}
        messages = list(errors)
        for lineno, user in entries:
            if id(user) in duplicate_ids:
                messages.append(
                    f"Duplicate Name at Line {lineno}: '{user.name}' "
                    f"({user.department}) already appears earlier in the list."
                )
        return valid_users, messages

    # -------------------------------------------------------------- validation
    @staticmethod
    def _name_key(name: str) -> str:
        return " ".join(name.split()).casefold()

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into (first occurrences, duplicated later occurrences)."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = self._name_key(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def commit_list(self, users, source: str, load_mode: str) -> None:
        """Store the confirmed participant list."""
        self.users = list(users)
        self.source = source
        self.load_mode = load_mode
        self.loaded_at = datetime.datetime.now()
        self.is_valid = bool(self.users)

    # ------------------------------------------------------------------ groups
    def get_group_info(self, users) -> dict:
        """Return a mapping of department name to member count."""
        counts: dict[str, int] = {}
        for user in users:
            department = " ".join(user.department.split())
            counts[department] = counts.get(department, 0) + 1
        return dict(sorted(counts.items()))
