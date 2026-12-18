"""List loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.defaults import DEFAULT_TEAM_LIST
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    _DELIMITER_PATTERN = re.compile(r"[,;]")

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building list."""
        users = [User(name, department) for name, department in DEFAULT_TEAM_LIST]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file.

        Returns valid users and a list of error messages. Invalid lines are
        skipped and reported with their line number.
        """
        users: list[User] = []
        errors: list[str] = []

        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: '{path}'"]
        except UnicodeDecodeError as exc:
            return [], [f"File Error: cannot decode '{path}' as UTF-8: {exc}"]
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in self._DELIMITER_PATTERN.split(text)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    f"(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))

        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into unique valid users and duplicate entries.

        The first occurrence of a name is kept as valid; later occurrences
        are returned as duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = " ".join(user.name.split()).casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department -> number of people, sorted by department name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0].casefold()))
