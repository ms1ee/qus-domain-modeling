"""Participant list loading, validation and group extraction."""

import re
from datetime import datetime
from typing import Optional

from lottery_system.models import User, normalize

DEFAULT_USERS = [
    ("Li Bin", "Technology Department"),
    ("Wang Hao", "Technology Department"),
    ("Zhang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Chen Qixian", "Product Department"),
    ("Zhou Ting", "Product Department"),
    ("Sun Mei", "Product Department"),
    ("Wu Jun", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Gao Yan", "Cheng Ru Group"),
    ("Lin Feng", "Cheng Ru Group"),
    ("Tang Xin", "Cheng Ru Group"),
    ("Song Ke", "Cheng Ru Group"),
    ("Jin Duo", "Marketing Department"),
    ("Han Bo", "Marketing Department"),
    ("Yu Fang", "Marketing Department"),
    ("Feng Lan", "Marketing Department"),
    ("Deng Hui", "Operations Department"),
    ("Xiao Ming", "Operations Department"),
    ("Cao Yu", "Operations Department"),
    ("Peng Li", "Operations Department"),
    ("Qian Hong", "Finance Department"),
    ("Shen Jie", "Finance Department"),
    ("Lu Qing", "Finance Department"),
    ("Fu Rong", "Finance Department"),
]

# Accepted field separators: comma (preferred), tab, semicolon, pipe.
_SEPARATOR_RE = re.compile(r"\s*[,\t;|]\s*")


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self):
        self.source_mode: Optional[str] = None
        self.file_path: Optional[str] = None
        self.loaded_at: Optional[datetime] = None

    def load_default_list(self):
        """Load the built-in team building list. Returns (users, errors)."""
        users = [User(name, department) for name, department in DEFAULT_USERS]
        self.source_mode = "default"
        self.file_path = None
        self.loaded_at = datetime.now()
        return users, []

    def load_custom_list(self, path):
        """Load a custom txt list (one 'Name,Department' per line). Returns (users, errors)."""
        users, errors = self._load_from_path(path)
        self.source_mode = "custom"
        self.file_path = path
        self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path):
        """Parse a line-based txt file. Returns (users, errors)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                lines = fh.read().splitlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        users = []
        errors = []
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in _SEPARATOR_RE.split(line)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error: Line {lineno}: '{line}' "
                    "(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users):
        """Remove duplicate names. Returns (valid_users, duplicates)."""
        seen = set()
        valid = []
        duplicates = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users):
        """Return a mapping of department name to number of members."""
        info = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
