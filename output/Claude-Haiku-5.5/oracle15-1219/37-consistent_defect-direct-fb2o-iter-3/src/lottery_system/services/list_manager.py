"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.models import User


DEFAULT_LIST_LINES = [
    "Zhang San;Technology Department",
    "Li Si;Technology Department",
    "Wang Wu;Technology Department",
    "Zhao Liu;Product Department",
    "Sun Qi;Product Department",
    "Zhou Ba;Product Department",
    "Wu Jiu;Marketing Department",
    "Zheng Shi;Marketing Department",
    "Chen Qixian;Cheng Ru group",
    "Jin Duo;Cheng Ru group",
    "Ma Jiaqi;Cheng Ru group",
    "Liu Yi;Cheng Ru group",
    "Gao Er;Cheng Ru group",
    "Li Bin;Human Resources Department",
    "Xu San;Finance Department",
    "He Si;Finance Department",
]

_SPLIT_RE = re.compile(r"[,;]")


class ListManager:
    """Manages participant lists loaded from the built-in data or a txt file."""

    def __init__(self) -> None:
        self.users: list[User] = []

    # ------------------------------------------------------------------ loading
    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.users = users
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: "Name,Department" (or "Name;Department")."""
        users, errors = self._load_from_path(path)
        self.users = users
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError) as e:
            reason = getattr(e, "strerror", None) or str(e)
            return [], [f"File Error: cannot read '{path}' ({reason})"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            parts = [p.strip() for p in _SPLIT_RE.split(stripped)]
            if len(parts) != 2 or not all(parts):
                errors.append(
                    f"Format Error on Line {line_no}: '{stripped}' "
                    f"(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    # --------------------------------------------------------------- validation
    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of each name is valid; later occurrences of the
        same name are reported as duplicates.
        """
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

    # ------------------------------------------------------------------- groups
    def get_group_info(self, users) -> dict:
        """Return a mapping of department name -> number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
