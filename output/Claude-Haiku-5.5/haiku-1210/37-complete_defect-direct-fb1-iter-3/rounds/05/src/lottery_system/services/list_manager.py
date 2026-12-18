"""Participant list loading, validation and group extraction."""
from __future__ import annotations

from lottery_system.models import User, normalize

DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Operations Department"),
    ("Li Bin", "Marketing Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Product Department"),
    ("Wang Wu", "Operations Department"),
    ("Zhao Liu", "Marketing Department"),
    ("Sun Qi", "Cheng Ru Group"),
    ("Zhou Ba", "Cheng Ru Group"),
    ("Wu Jiu", "Technology Department"),
    ("Zheng Shi", "Product Department"),
    ("Feng Yi", "Finance Department"),
    ("Chen Er", "Cheng Ru Group"),
    ("Liu Yang", "Human Resources Department"),
    ("Gao Ming", "Finance Department"),
    ("Lin Hao", "Product Department"),
]

FALLBACK_ENCODINGS = ("utf-8-sig", "gbk")


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    @staticmethod
    def _read_lines(path: str) -> list[str]:
        """Read the file trying several encodings. Raises OSError/UnicodeDecodeError."""
        with open(path, "rb") as handle:
            raw = handle.read()
        last_error: UnicodeDecodeError | None = None
        for encoding in FALLBACK_ENCODINGS:
            try:
                return raw.decode(encoding).splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Parse a txt file where each line is 'Name,Department Group'.

        Returns the successfully parsed users and a list of error messages.
        Malformed lines are reported and excluded from the users list.
        """
        try:
            lines = self._read_lines(path)
        except OSError as exc:
            reason = exc.strerror or str(exc)
            return [], [f"File Error: cannot read '{path}': {reason}"]
        except UnicodeDecodeError as exc:
            return [], [f"File Error: cannot decode '{path}': {exc}"]

        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = text.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return dict(sorted(info.items()))
