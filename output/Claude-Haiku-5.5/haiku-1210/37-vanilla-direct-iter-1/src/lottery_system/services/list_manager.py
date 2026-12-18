"""Participant list loading, verification and group statistics."""

from typing import Dict, List, Tuple

from lottery_system.default_data import DEFAULT_USERS
from lottery_system.models import User


def _read_text(path: str) -> str:
    """Read a text file trying UTF-8 (with BOM) first, then GBK."""
    with open(path, "rb") as handle:
        raw = handle.read()
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("unsupported text encoding")


class ListManager:
    """Loads and verifies participant lists."""

    EXPECTED_FORMAT = "Name,Department Group"

    def load_default_list(self) -> Tuple[List[User], List[str]]:
        """Return the built-in default participant list and no errors."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> Tuple[List[User], List[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> Tuple[List[User], List[str]]:
        try:
            content = _read_text(path)
        except (OSError, ValueError) as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})"]

        users: List[User] = []
        errors: List[str] = []
        for line_no, raw_line in enumerate(content.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    f"(expected format: {self.EXPECTED_FORMAT})"
                )
                continue
            users.append(User(parts[0], parts[1]))

        if not users and not errors:
            errors.append("File Error: the file contains no participant data")
        return users, errors

    def validate_users(self, users: List[User]) -> Tuple[List[User], List[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        seen = set()
        valid: List[User] = []
        duplicates: List[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: List[User]) -> Dict[str, int]:
        """Return a mapping of department group name to headcount."""
        info: Dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
