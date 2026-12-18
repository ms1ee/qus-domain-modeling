"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Chen Qixian,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Product Department",
    "Jin Duo,Marketing Department",
    "Liu Hao,Marketing Department",
    "Qian Ming,Marketing Department",
    "Cheng Ru,Cheng Ru group",
    "Xu Ming,Cheng Ru group",
    "Gao Yang,Cheng Ru group",
    "Lin Xiao,Cheng Ru group",
    "Ma Jiaqi,Operations Department",
    "Li Bin,Operations Department",
    "Han Bing,Operations Department",
    "He Yu,Operations Department",
    "Song Tao,Operations Department",
]


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    SOURCE_DEFAULT = "default"
    SOURCE_CUSTOM = "custom"

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.total_count: int = 0
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self._record(self.SOURCE_DEFAULT, None, users, errors)
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        users, errors = self._load_from_path(path)
        self._record(self.SOURCE_CUSTOM, path, users, errors)
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file. Each line must be 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) users and duplicated name entries."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of members in each department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info

    def _record(self, source: str, path: str | None, users: list[User], errors: list[str]) -> None:
        self.source_type = source
        self.file_path = path
        self.total_count = len(users)
        self.is_valid = not errors and bool(users)
