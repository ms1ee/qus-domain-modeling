"""List loading, verification and group extraction."""
from __future__ import annotations

import re

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Chen Qixian;Finance Department",
    "Jin Duo;Operations Department",
    "Ma Jiaqi;Human Resources Department",
    "Li Bin;Product Department",
    "Zhang San;Technology Department",
    "Li Si;Technology Department",
    "Wang Wu;Product Department",
    "Zhao Liu;Product Department",
    "Sun Qi;Operations Department",
    "Zhou Ba;Operations Department",
    "Wu Jiu;Human Resources Department",
    "Zheng Shi;Finance Department",
    "Cheng Ru;Cheng Ru group",
    "Feng Yi;Cheng Ru group",
    "Han Mei;Cheng Ru group",
]

_SEPARATOR_PATTERN = re.compile(r"[;,]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except UnicodeDecodeError as exc:
            return [], [f"File Error: file is not valid UTF-8 text: {exc}"]
        except OSError as exc:
            return [], [f"File Error: cannot read file {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        """Parse raw text lines into users, collecting format errors."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = _SEPARATOR_PATTERN.split(text)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid unique users and duplicate entries.

        The first occurrence of each name is kept as valid; later
        occurrences are returned as duplicates.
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

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group to member count."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
