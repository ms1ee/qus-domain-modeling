"""Participant list management: loading, validation and group extraction."""
from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Li Bin,Technology Department
Zhang San,Technology Department
Wang Hao,Technology Department
Zhao Lei,Technology Department
Liu Yang,Product Department
Chen Mo,Product Department
Sun Xin,Product Department
Wang Ran,Cheng Ru Group
Liu Yao,Cheng Ru Group
Sun Mo,Cheng Ru Group
Chen Qixian,Operations Department
Gao Yue,Operations Department
Xu Lin,Operations Department
Jin Duo,Marketing Department
He Nan,Marketing Department
Lu Feng,Marketing Department
Ma Jiaqi,HR Department
Zheng Ting,HR Department
Hu Jing,HR Department
"""

FORMAT_HINT = "expected format 'Name,Department Group'"


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list. Returns (users, errors)."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        valid_users, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_messages(duplicates))
        return valid_users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Returns (valid users, errors).

        Invalid lines and duplicate names are reported in errors and are
        excluded from the returned valid users. The caller decides whether to
        keep the valid users (remove invalid data) or discard them (terminate).
        """
        users, errors = self._load_from_path(path)
        valid_users, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_messages(duplicates))
        return valid_users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file. Returns (users, errors)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                lines = fh.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' ({FORMAT_HINT})"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Remove duplicate names. Returns (valid_users, duplicates).

        The first occurrence of a name is kept; later occurrences are returned
        as duplicates.
        """
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group -> number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info

    def _duplicate_messages(self, duplicates: list[User]) -> list[str]:
        return [
            f"Duplicate Name: '{u.name}' ({u.department}) appears more than once and was ignored"
            for u in duplicates
        ]
