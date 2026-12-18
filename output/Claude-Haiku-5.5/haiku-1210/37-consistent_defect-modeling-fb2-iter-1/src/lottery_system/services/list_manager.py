"""Participant list loading, validation and group extraction."""

import os
import re

from lottery_system.default_data import DEFAULT_PARTICIPANTS_TEXT
from lottery_system.models import User
from lottery_system.utils import norm

_SPLIT_RE = re.compile(r"[,;]")


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self):
        """Load the built-in default team building list."""
        return self._parse_lines(DEFAULT_PARTICIPANTS_TEXT.splitlines())

    def load_custom_list(self, path):
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Read and parse a txt file. Each line: 'Name,Department Group'."""
        if not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            lines = self._read_lines(path)
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _read_lines(path):
        with open(path, "rb") as fh:
            raw = fh.read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gbk", errors="replace")
        return text.splitlines()

    @staticmethod
    def _parse_lines(lines):
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw_line in enumerate(lines, 1):
            line = raw_line.strip()
            if not line:
                continue
            parts = [p.strip() for p in _SPLIT_RE.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users):
        """Split users into valid (first occurrence kept) and duplicate entries."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = norm(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users):
        """Return a mapping of department name to number of members, sorted by name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
