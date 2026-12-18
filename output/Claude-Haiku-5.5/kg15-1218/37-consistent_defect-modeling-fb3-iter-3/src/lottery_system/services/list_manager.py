import re

from lottery_system.config import DEFAULT_USERS
from lottery_system.models import User


class ListManager:
    """Loads, validates and summarizes participant lists."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def load_default_list(self):
        users = [User(name, dept) for name, dept in DEFAULT_USERS]
        return users, []

    def load_custom_list(self, path):
        import os

        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: '{path}'"]
        return self._load_from_path(path)

    def _load_from_path(self, path):
        lines, error = self._read_lines(path)
        if error is not None:
            return [], [error]

        users = []
        errors = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [p.strip() for p in re.split(r"[;,]", line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0], parts[1]))
        return users, errors

    def _read_lines(self, path):
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines(), None
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return None, f"File Error: cannot read '{path}': {exc}"
        return None, f"File Error: unsupported text encoding in '{path}'"

    def validate_users(self, users):
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        info = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
