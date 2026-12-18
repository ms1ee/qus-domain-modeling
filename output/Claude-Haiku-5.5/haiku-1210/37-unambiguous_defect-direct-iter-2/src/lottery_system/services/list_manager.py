"""Participant list loading, validation and group extraction."""

import os
import re

from lottery_system.models import User

FORMAT_HINT = "expected format 'Name,Department'"

DEFAULT_LIST_TEXT = """\
Li Bin,Technology Department
Wang Hao,Technology Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Sun Ting,Technology Department
Xu Lei,Technology Department
Ma Jiaqi,Product Department
Zhou Min,Product Department
Gao Fei,Product Department
Lin Xia,Product Department
He Jun,Product Department
Luo Yan,Product Department
Cheng Ru,Cheng Ru Group
Yao Qian,Cheng Ru Group
Shen Yi,Cheng Ru Group
Tang Hui,Cheng Ru Group
Feng Bo,Cheng Ru Group
Jin Duo,Marketing Department
Zhao Lan,Marketing Department
Qian Hong,Marketing Department
Han Tao,Marketing Department
Chen Qixian,Finance Department
Song Ke,Finance Department
Deng Rui,Finance Department
Xie Ping,Finance Department
Huang Mei,Operations Department
Wu Chen,Operations Department
Xiao Long,Operations Department
Yuan Jie,Operations Department
"""

_SPLIT_PATTERN = re.compile(r"[,\t]")
_ENCODINGS = ("utf-8-sig", "gbk")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a line-based txt file (one 'Name,Department' per line)."""
        if not path or not os.path.isfile(path):
            return [], [f"File not found: {path}"]

        lines = None
        last_error = None
        for encoding in _ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    lines = handle.read().splitlines()
                break
            except UnicodeDecodeError as exc:
                last_error = exc
            except OSError as exc:
                return [], [f"Unable to read file '{path}': {exc}"]

        if lines is None:
            return [], [f"Unable to decode file '{path}': {last_error}"]

        return self._parse_lines(lines)

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        """Parse raw lines into users, collecting format errors by line number."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in _SPLIT_PATTERN.split(text)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' ({FORMAT_HINT})"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid unique users and repeated (duplicate) entries.

        A name that appears again later is reported as a duplicate; the first
        occurrence is kept in valid_users.
        """
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = " ".join(user.name.split()).casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department name to number of people."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
