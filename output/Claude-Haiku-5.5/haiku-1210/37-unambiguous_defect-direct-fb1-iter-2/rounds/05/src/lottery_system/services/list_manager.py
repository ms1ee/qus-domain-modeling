"""Participant list loading, verification and group extraction."""
from __future__ import annotations

import os
import re

from lottery_system.data.defaults import DEFAULT_USERS
from lottery_system.models import User

_SEPARATOR_RE = re.compile(r"[,;\t]")


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        valid_users, duplicates = self.validate_users(users)
        errors = [
            f"Duplicate Name: '{u.name}' ({u.department}) already exists in the list."
            for u in duplicates
        ]
        return valid_users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list (one 'Name,Department' per line).

        Returns the valid, de-duplicated users and all detected issues
        (format errors and duplicate names).
        """
        users, errors = self._load_from_path(path)
        valid_users, duplicates = self.validate_users(users)
        for u in duplicates:
            errors.append(
                f"Duplicate Name: '{u.name}' ({u.department}) already exists in the list."
            )
        return valid_users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file. Lines must be 'Name,Department'.

        Lines that cannot be parsed are reported as format errors naming the
        line as 'Line N' and are excluded from the returned users.
        """
        users: list[User] = []
        errors: list[str] = []
        clean_path = os.path.expanduser(path.strip().strip('"').strip("'"))

        try:
            with open(clean_path, "r", encoding="utf-8-sig") as handle:
                for line_no, raw_line in enumerate(handle, start=1):
                    line = raw_line.strip()
                    if not line:
                        continue
                    parts = [part.strip() for part in _SEPARATOR_RE.split(line)]
                    if len(parts) != 2 or not all(parts):
                        errors.append(
                            f"Format Error at Line {line_no}: '{line}' "
                            f"(expected format: Name,Department)"
                        )
                        continue
                    users.append(User(name=parts[0], department=parts[1]))
        except FileNotFoundError:
            errors.append(f"File Error: file not found: {clean_path}")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"File Error: cannot read file {clean_path}: {exc}")

        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group -> number of people."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
