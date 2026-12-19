"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re

from lottery_system.models import User

DEFAULT_LIST_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Product Department",
    "Zhao Liu,Product Department",
    "Chen Qixian,Marketing Department",
    "Jin Duo,Human Resources Department",
    "Ma Jiaqi,Finance Department",
    "Li Bin,Operations Department",
    "Sun Qi,Cheng Ru Group",
    "Zhou Ba,Cheng Ru Group",
    "Wu Jiu,Cheng Ru Group",
    "Zheng Shi,Operations Department",
    "Feng Yi,Marketing Department",
    "Chu Er,Human Resources Department",
]

_SEPARATOR = re.compile(r"[,;]")


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.validation_status: str = "not_loaded"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.source_type = "default"
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: "Name,Department Group" or "Name;Department Group"."""
        users, errors = self._load_from_path(path)
        self.source_type = "custom"
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in _SEPARATOR.split(text)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - '{text}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). Only the first occurrence of a name is valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return department group -> number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
