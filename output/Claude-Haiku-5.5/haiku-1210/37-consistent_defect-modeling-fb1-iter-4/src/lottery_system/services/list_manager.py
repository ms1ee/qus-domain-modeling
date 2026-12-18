"""Participant list loading, verification and group extraction."""

import os
import re

from lottery_system.models import User


ENTRY_SEPARATOR_PATTERN = re.compile(r"[;,]")

DEFAULT_LIST_TEXT = """\
Li Bin,Product Department
Chen Qixian,Cheng Ru Group
Jin Duo,Cheng Ru Group
Ma Jiaqi,Technology Department
Wang Hao,Cheng Ru Group
Liu Min,Cheng Ru Group
Zhao Lei,Cheng Ru Group
Sun Yue,Cheng Ru Group
Zhou Ting,Cheng Ru Group
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
Zhao Liu,Technology Department
Qian Qi,Technology Department
Sun Ba,Technology Department
Zhou Jiu,Product Department
Wu Shi,Product Department
Zheng Yi,Product Department
Feng Er,Product Department
Chen San,Product Department
Chu Si,Marketing Department
Wei Wu,Marketing Department
Jiang Liu,Marketing Department
Shen Qi,Marketing Department
Han Ba,Human Resources Department
Yang Jiu,Human Resources Department
Zhu Shi,Human Resources Department
Qin Yi,Human Resources Department
Xu Er,Finance Department
He San,Finance Department
Lv Si,Finance Department
Shi Wu,Finance Department
"""


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def __init__(self):
        self.load_mode = None
        self.source_file = None
        self.verification_status = "not_loaded"

    def load_default_list(self):
        """Load the built-in team building list. Returns (users, errors)."""
        self.load_mode = "default"
        self.source_file = None
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.verification_status = "passed" if not errors else "failed"
        return users, errors

    def load_custom_list(self, path):
        """Load a custom txt list. Returns (users, errors)."""
        self.load_mode = "custom"
        users, errors = self._load_from_path(path)
        self.verification_status = "passed" if not errors else "failed"
        return users, errors

    def _load_from_path(self, path):
        """Read a file and parse its lines. Returns (users, errors)."""
        self.source_file = path
        if not path or not os.path.isfile(path):
            return [], [f"File Error - file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="gbk") as handle:
                    lines = handle.read().splitlines()
            except (UnicodeDecodeError, OSError) as exc:
                return [], [f"File Error - cannot decode file: {exc}"]
        except OSError as exc:
            return [], [f"File Error - cannot read file: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines):
        """Parse 'Name,Department Group' (or ';') lines. Returns (users, errors)."""
        users = []
        errors = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = ENTRY_SEPARATOR_PATTERN.split(text)
            if len(parts) != 2:
                errors.append(
                    f"Line {line_no}: Format Error - '{text}' "
                    f"(expected 'Name,Department Group' or 'Name;Department Group')"
                )
                continue
            name = parts[0].strip()
            department = parts[1].strip()
            if not name or not department:
                errors.append(
                    f"Line {line_no}: Format Error - '{text}' "
                    f"(name or department group is empty)"
                )
                continue
            users.append(User(name=name, department=department))
        return users, errors

    def validate_users(self, users):
        """Split users into (valid_users, duplicates).

        The first occurrence of a name is valid; later occurrences are duplicates.
        """
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a mapping of department name to number of members."""
        counts = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
