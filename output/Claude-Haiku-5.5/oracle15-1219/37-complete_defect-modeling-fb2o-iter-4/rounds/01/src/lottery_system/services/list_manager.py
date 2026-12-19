"""Participant list loading, validation and group extraction."""

from typing import Dict, List, Tuple

from lottery_system.config import DEFAULT_PARTICIPANTS_TEXT
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self):
        self.source_mode: str = ""
        self.file_path: str = ""
        self.is_valid: bool = False

    def load_default_list(self) -> Tuple[List[User], List[str]]:
        """Load the built-in default team building list."""
        self.source_mode = "default"
        self.file_path = ""
        users, errors = self._parse_lines(DEFAULT_PARTICIPANTS_TEXT.splitlines())
        self.is_valid = not errors
        return users, errors

    def load_custom_list(self, path) -> Tuple[List[User], List[str]]:
        """Load a custom txt list uploaded by the user."""
        self.source_mode = "custom"
        self.file_path = str(path)
        return self._load_from_path(path)

    def _load_from_path(self, path) -> Tuple[List[User], List[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            self.is_valid = False
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            self.is_valid = False
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users, errors = self._parse_lines(lines)
        self.is_valid = not errors
        return users, errors

    @staticmethod
    def _parse_lines(lines) -> Tuple[List[User], List[str]]:
        users: List[User] = []
        errors: List[str] = []
        for line_no, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            parts = raw.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - '{raw.strip()}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> Tuple[List[User], List[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        seen = set()
        valid: List[User] = []
        duplicates: List[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> Dict[str, int]:
        """Return the number of people in each department group."""
        counts: Dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
