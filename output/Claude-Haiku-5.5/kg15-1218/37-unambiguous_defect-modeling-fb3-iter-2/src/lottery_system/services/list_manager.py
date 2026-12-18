"""Participant list loading, validation and group extraction."""

import os

from lottery_system.models import User, normalize_text


DEFAULT_LIST_TEXT = """\
# Built-in team building participant list
# Format: name,department
Zhang Wei,Technology Department
Li Na,Technology Department
Chen Qixian,Technology Department
Lin Chao,Technology Department
Wang Fang,Product Department
Liu Yang,Product Department
Ma Jiaqi,Product Department
Tang Mei,Product Department
Jin Duo,Cheng Ru Group
Sun Hao,Cheng Ru Group
Zhou Ming,Cheng Ru Group
Wu Lei,Cheng Ru Group
Zhao Jing,Marketing Department
Xu Yan,Marketing Department
Hu Tao,Marketing Department
Guo Ling,Marketing Department
Li Bin,Operations Department
Feng Yu,Operations Department
He Xin,Operations Department
Gao Peng,Operations Department
"""


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self):
        pass

    def load_default_list(self):
        """Load the built-in default participant list.

        Returns (users, errors).
        """
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path):
        """Load a custom txt participant list from the given path.

        Returns (users, errors).
        """
        return self._load_from_path(path)

    def _load_from_path(self, path):
        """Read a txt file and parse it line by line.

        Each valid line has the form: name,department
        Blank lines and lines starting with '#' are ignored.
        Returns (users, errors).
        """
        if not path or not os.path.isfile(path):
            return [], [f"File Error: '{path}' does not exist or is not a file."]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines):
        """Parse raw text lines into users, collecting format errors."""
        users = []
        errors = []
        for line_no, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = [part.strip() for part in stripped.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{stripped}' "
                    f"(expected format: name,department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users):
        """Detect duplicate names.

        The first occurrence of each name is kept as valid; later occurrences
        are returned as duplicates.
        Returns (valid_users, duplicates).
        """
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            key = normalize_text(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a mapping of department group name to member count."""
        counts = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
