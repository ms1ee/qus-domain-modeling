"""Participant list loading, validation and group extraction."""

import os

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Technology Department",
    "Ma Jiaqi,Product Department",
    "Li Bin,Marketing Department",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Operations Department",
    "Zhao Liu,Cheng Ru Group",
    "Sun Qi,Cheng Ru Group",
    "Zhou Ba,Cheng Ru Group",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Operations Department",
    "Feng Yi,Product Department",
    "Chen Er,Cheng Ru Group",
    "Liu Yang,Technology Department",
    "Gao Ming,Marketing Department",
    "Lin Hao,Operations Department",
]


def parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
    """Parse "Name,Department Group" lines into users and format errors."""
    users: list[User] = []
    errors: list[str] = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            errors.append(
                f"Format Error at Line {line_no}: '{line}' "
                f"(expected 'Name,Department Group')"
            )
            continue
        users.append(User(name=parts[0], department=parts[1]))
    return users, errors


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        if not path.lower().endswith(".txt"):
            return [], [f"File Error: '{path}' is not a .txt file."]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a list file, returning users and error messages."""
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        text = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            return [], [f"File Error: cannot decode '{path}' (use UTF-8 or GBK)."]

        return parse_lines(text.splitlines())

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicate (repeated) entries."""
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
        """Return the number of people in each department group, sorted by group name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
