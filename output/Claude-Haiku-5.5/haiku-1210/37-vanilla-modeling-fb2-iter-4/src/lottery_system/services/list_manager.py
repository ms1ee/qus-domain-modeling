"""Participant list loading, validation and group extraction."""

import os

from lottery_system.default_data import DEFAULT_PARTICIPANTS
from lottery_system.models import User


class ListManager:
    """Loads participant lists from the built-in default or from custom txt files."""

    def load_default_list(self):
        users = []
        errors = []
        for line_no, (name, department) in enumerate(DEFAULT_PARTICIPANTS, start=1):
            name = name.strip()
            department = department.strip()
            if not name or not department:
                errors.append(
                    f"Format Error - Line {line_no}: default entry is incomplete "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name, department))
        return users, errors

    def load_custom_list(self, path):
        cleaned = (path or "").strip().strip('"').strip("'")
        if not cleaned:
            return [], ["File Error: no file path provided."]
        return self._load_from_path(os.path.expanduser(cleaned))

    def _load_from_path(self, path):
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except UnicodeDecodeError:
            return [], [f"File Error: file is not valid UTF-8 text: {path}"]
        except OSError as exc:
            return [], [f"File Error: cannot read {path} ({exc.strerror or exc})"]

        users = []
        errors = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            user = self._parse_line(line)
            if user is None:
                errors.append(
                    f"Format Error - Line {line_no}: '{line}' (expected 'Name,Department Group')"
                )
            else:
                users.append(user)
        return users, errors

    @staticmethod
    def _parse_line(line):
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            return None
        return User(parts[0], parts[1])

    def validate_users(self, users):
        """Keep the first occurrence of each name (case-insensitive); the rest are duplicates."""
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        counts = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
