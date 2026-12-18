"""Participant list loading, verification and group extraction."""

from lottery_system.default_data import DEFAULT_USERS
from lottery_system.models import User


def _name_key(name: str) -> str:
    """Key used to decide whether two entries refer to the same person."""
    return " ".join((name or "").split()).casefold()


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a line-based txt file.

        Blank lines and lines starting with '#' are skipped. Every other line
        must contain exactly two non-empty comma-separated fields. Malformed
        lines are reported as errors with their line number and are excluded.
        """
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        except UnicodeDecodeError as exc:
            return [], [f"File Error: '{path}' is not a valid UTF-8 text file: {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - '{line}' "
                    "(expected format: Name,Department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid unique users and duplicate entries.

        The first occurrence of each name is kept as valid; later occurrences
        of the same name (ignoring case and extra whitespace) are duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = _name_key(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of people in each department group."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
