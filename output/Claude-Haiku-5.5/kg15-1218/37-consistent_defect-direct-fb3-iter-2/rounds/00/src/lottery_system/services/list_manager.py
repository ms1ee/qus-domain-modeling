"""Participant list loading, verification and group extraction."""

import re

from lottery_system.constants import DEFAULT_USER_LINES
from lottery_system.models import User, clean_text, normalize

# Accept ASCII comma, ASCII semicolon and full-width comma as field separators.
_FIELD_SEPARATORS = re.compile(r"[,;\uff0c]")
_ENCODINGS = ("utf-8-sig", "gbk")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        return self._parse_lines(DEFAULT_USER_LINES)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})."]

        text = None
        for encoding in _ENCODINGS:
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            return [], [f"File Error: '{path}' is not a valid UTF-8 or GBK text file."]

        return self._parse_lines(text.splitlines())

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw_line in enumerate(lines, start=1):
            text = raw_line.strip()
            if not text:
                continue
            fields = _FIELD_SEPARATORS.split(text)
            if len(fields) != 2:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            name = clean_text(fields[0])
            department = clean_text(fields[1])
            if not name or not department:
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    f"(name and department group must not be empty)"
                )
                continue
            users.append(User(name, department))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Keep the first occurrence of each name; return (valid_users, duplicates)."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict:
        """Return {department: number_of_people}, in order of first appearance."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
