"""Participant list loading, validation and group information."""

import os

from ..models import User

SEPARATORS = (",", ";", "\uff0c", "\uff1b")  # ASCII and full-width comma/semicolon

DEFAULT_LIST_TEXT = """Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
Zhao Liu,Product Department
Sun Qi,Product Department
Zhou Ba,Product Department
Wu Jiu,Marketing Department
Zheng Shi,Marketing Department
Chen Qixian,Cheng Ru Group
Jin Duo,Cheng Ru Group
Ma Jiaqi,Cheng Ru Group
Han Mei,Cheng Ru Group
Xu Ming,Cheng Ru Group
Li Bin,Human Resources Department
Liu Yang,Human Resources Department
Gao Hao,Finance Department
Lin Xiao,Finance Department
Deng Yu,Operations Department
"""


def _parse_lines(lines):
    """Parse 'Name,Department' lines. Returns (users, errors)."""
    users: list[User] = []
    errors: list[str] = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        positions = [line.find(sep) for sep in SEPARATORS if sep in line]
        if not positions:
            errors.append(
                f"Format Error at Line {line_no}: '{line}' "
                "(expected format 'Name,Department Group')"
            )
            continue
        pos = min(positions)
        name = line[:pos].strip()
        department = line[pos + 1:].strip()
        if not name or not department:
            errors.append(
                f"Format Error at Line {line_no}: '{line}' "
                "(name or department group is empty)"
            )
            continue
        users.append(User(name=name, department=department))
    return users, errors


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return _parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a file and parse its lines. Tries utf-8 first, then gbk."""
        content = None
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    content = handle.read()
                break
            except UnicodeDecodeError as exc:
                last_error = exc
            except OSError as exc:
                return [], [f"File Error: cannot read '{path}': {exc}"]
        if content is None:
            return [], [f"File Error: cannot decode '{path}': {last_error}"]
        return _parse_lines(content.splitlines())

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is valid."""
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

    def get_group_info(self, users) -> dict:
        """Return a mapping of department name to member count, sorted by name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
