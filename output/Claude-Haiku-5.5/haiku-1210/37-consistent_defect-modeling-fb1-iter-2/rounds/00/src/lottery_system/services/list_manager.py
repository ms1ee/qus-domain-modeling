"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import os
import re

from lottery_system.defaults import DEFAULT_PARTICIPANTS
from lottery_system.models import User

_SEPARATOR = re.compile(r"[,;]")


class ListManager:
    def __init__(self):
        self.load_mode = None          # "default" | "custom" | None
        self.source_file_path = None   # str | None
        self.is_valid = False

    # ------------------------------------------------------------------ loading
    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, dept) for name, dept in DEFAULT_PARTICIPANTS]
        self.load_mode = "default"
        self.source_file_path = None
        valid, duplicates = self.validate_users(users)
        errors = self._duplicate_errors(duplicates)
        self.is_valid = bool(valid)
        return valid, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        self.load_mode = "custom"
        self.source_file_path = path
        users, errors = self._load_from_path(path)
        valid, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_errors(duplicates))
        self.is_valid = bool(valid)
        return valid, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []

        if not path or not os.path.isfile(path):
            errors.append(f"File Error: file not found: {path}")
            return users, errors

        try:
            with open(path, encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"File Error: cannot read '{path}': {exc}")
            return users, errors

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _SEPARATOR.split(line)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            name = " ".join(parts[0].split())
            department = " ".join(parts[1].split())
            users.append(User(name, department))

        return users, errors

    # --------------------------------------------------------------- validation
    def validate_users(self, users) -> tuple[list[User], list[User]]:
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

    @staticmethod
    def _duplicate_errors(duplicates) -> list[str]:
        return [
            f"Duplicate Entry: '{u.name}' ({u.department}) appears more than once and is ignored."
            for u in duplicates
        ]

    # ------------------------------------------------------------------ groups
    def get_group_info(self, users) -> dict:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
