"""Participant list loading, validation and group extraction."""

import os
import re
from datetime import datetime

from lottery_system.defaults import DEFAULT_LIST_TEXT
from lottery_system.models import User, normalize

_FIELD_SEPARATOR = re.compile(r"[,\t]")


class ListManager:
    """Loads participant lists from the built-in default or from a custom txt file."""

    def __init__(self):
        self.source_mode = None
        self.file_path = None
        self.is_validated = False
        self.loaded_at = None

    def load_default_list(self):
        """Load the built-in team building list. Returns (users, errors)."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.source_mode = "default"
        self.file_path = None
        self.is_validated = False
        self.loaded_at = datetime.now()
        return users, errors

    def load_custom_list(self, path):
        """Load a custom txt list (one 'Name,Department' per line). Returns (users, errors)."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Read and parse a txt file. Returns (users, errors)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users, errors = self._parse_lines(lines)
        self.source_mode = "custom"
        self.file_path = path
        self.is_validated = False
        self.loaded_at = datetime.now()
        return users, errors

    def _parse_lines(self, lines):
        """Parse raw lines into users and format error messages."""
        users = []
        errors = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _FIELD_SEPARATOR.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' (expected 'Name,Department')"
                )
                continue
            users.append(User(parts[0], parts[1], line_number))
        return users, errors

    def validate_users(self, users):
        """Detect duplicate names. The first occurrence is kept as valid.

        Returns (valid_users, duplicates).
        """
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        self.is_validated = True
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a dict mapping department (group) name to its member count."""
        counts = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
