"""Participant list loading, validation and group information."""

from lottery_system.common import DEFAULT_LIST_LINES, normalize
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self):
        pass

    def load_default_list(self):
        """Load the built-in team building list.

        Returns (users, errors).
        """
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path):
        """Load a custom txt list from the given path.

        Returns (users, errors).
        """
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Read a txt file (one 'Name,Department' per line) and parse it.

        Returns (users, errors).
        """
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines):
        """Parse lines into users, collecting format errors per line number."""
        users = []
        errors = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected format: Name,Department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users):
        """Detect duplicate names.

        Returns (valid_users, duplicates). The first occurrence of each name is
        considered valid; later occurrences are reported as duplicates.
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
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a mapping of department name to number of people."""
        counts = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
