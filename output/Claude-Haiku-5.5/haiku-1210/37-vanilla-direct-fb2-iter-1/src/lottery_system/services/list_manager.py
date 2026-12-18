"""Participant list loading, verification and group extraction."""
from lottery_system.constants import DEFAULT_USERS
from lottery_system.models import User, normalize


class ListManager:
    """Loads and verifies participant lists."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in default team building list."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group'."""
        return self._load_from_path(path)

    def _read_lines(self, path: str) -> list[str]:
        """Read all lines of a file, trying several encodings.

        Raises OSError if the file cannot be opened or decoded.
        """
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise OSError(f"unsupported text encoding ({last_error})")

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file into users, collecting format error messages."""
        try:
            lines = self._read_lines(path)
        except OSError as exc:
            reason = exc.strerror or str(exc)
            return [], [f"File Error: cannot read '{path}' ({reason})"]

        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {lineno}: Format Error - '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid users, duplicate entries).

        The first occurrence of a name is valid; later occurrences are duplicates.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
