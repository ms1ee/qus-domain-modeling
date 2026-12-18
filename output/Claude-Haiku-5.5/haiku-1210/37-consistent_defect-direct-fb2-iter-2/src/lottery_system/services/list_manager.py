"""Participant list loading, validation and group extraction."""

import os
import re

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San;Technology Department
Li Si;Technology Department
Wang Wu;Technology Department
Jin Duo;Technology Department
Zhao Liu;Product Department
Chen Qixian;Product Department
Sun Qi;Product Department
Zhou Ba;Product Department
Wu Jiu;Marketing Department
Li Bin;Marketing Department
Zheng Shi;Marketing Department
Feng Yi;Finance Department
Chu Er;Finance Department
Wei San;Human Resources Department
Jiang Si;Human Resources Department
Shen Wu;Operations Department
Han Liu;Operations Department
Ma Jiaqi;Cheng Ru group
Cheng Ru;Cheng Ru group
Yang Qi;Cheng Ru group
Zhu Ba;Cheng Ru group
Qin Jiu;Customer Success Department
Xu Shi;Customer Success Department
"""

_SPLIT_PATTERN = re.compile(r"[;,]")


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building participant list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt participant list from the given path."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'.

        Both ',' and ';' are accepted as separators. Empty lines are ignored.
        Returns (valid users, error messages).
        """
        if not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file"]
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                lines = fh.read().splitlines()
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="gbk") as fh:
                    lines = fh.read().splitlines()
            except (OSError, UnicodeDecodeError) as exc:
                return [], [f"File Error: cannot read '{path}': {exc}"]
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [p.strip() for p in _SPLIT_PATTERN.split(line, maxsplit=1)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {lineno}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicate (repeated name) entries."""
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
        """Return a mapping of department group -> number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
