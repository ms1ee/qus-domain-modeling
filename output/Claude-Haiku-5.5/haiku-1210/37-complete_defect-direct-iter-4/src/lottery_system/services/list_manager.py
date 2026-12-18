"""List loading, verification and group information extraction."""

import os

from lottery_system.default_data import DEFAULT_USER_LINES
from lottery_system.models import User


class ListManager:
    """Loads participant lists and validates them."""

    def load_default_list(self):
        """Load the built-in default team building list.

        Returns (users, errors).
        """
        return self._parse_lines(DEFAULT_USER_LINES)

    def load_custom_list(self, path):
        """Load a custom txt list where each line is "Name,Department Group".

        Returns (users, errors).
        """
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
        return self._parse_lines(lines)

    def _parse_lines(self, lines):
        """Parse raw lines into users. Malformed lines produce error messages."""
        users = []
        errors = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users):
        """Detect duplicate names.

        Returns (valid_users, duplicates). The first occurrence of a name is kept
        in valid_users; later occurrences are returned in duplicates.
        """
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a dict mapping department group -> number of people."""
        info = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return dict(sorted(info.items()))
