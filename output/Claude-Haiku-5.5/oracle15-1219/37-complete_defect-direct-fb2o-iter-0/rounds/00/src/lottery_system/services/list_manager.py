"""Participant list loading, validation and group statistics."""

from __future__ import annotations

import os

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Chen Qixian,Cheng Ru Group
Jin Duo,Product Department
Li Bin,Technology Department
Ma Jiaqi,Marketing Department
Zhang San,Technology Department
Li Si,Product Department
Wang Wu,Marketing Department
Zhao Liu,Finance Department
Sun Qi,Human Resources Department
Zhou Ba,Cheng Ru Group
Wu Jiu,Technology Department
Zheng Shi,Product Department
Feng Yi,Cheng Ru Group
Chu Er,Finance Department
Wei San,Marketing Department
Jiang Si,Technology Department
Shen Wu,Human Resources Department
Han Liu,Product Department
Yang Qi,Cheng Ru Group
Zhu Ba,Marketing Department
Qin Jiu,Technology Department
You Shi,Finance Department
"""


class ListManager:
    """Loads and verifies participant lists."""

    FILE_ENCODINGS = ("utf-8-sig", "gbk")

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Return the built-in team building list and any errors."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group'."""
        if not os.path.isfile(path):
            return [], [f"File Error - file not found: {path}"]
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read and parse a txt file, collecting format errors per line."""
        content = None
        last_error: Exception | None = None
        for encoding in self.FILE_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    content = handle.read()
                break
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
            except OSError as exc:
                return [], [f"File Error - cannot read '{path}': {exc}"]
        if content is None:
            return [], [f"File Error - cannot decode '{path}': {last_error}"]
        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department Group', got '{line}'"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence of each name) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict:
        """Return department name -> number of people, sorted by department."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
