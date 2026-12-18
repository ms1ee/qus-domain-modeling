"""Participant list loading, validation and group extraction."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San;Technology Department
Li Si;Technology Department
Wang Wu;Technology Department
Chen Qixian;Technology Department
Zhao Liu;Product Department
Sun Qi;Product Department
Zhou Ba;Product Department
Wu Jiu;Product Department
Zheng Shi;Marketing Department
Feng Yi;Marketing Department
Chen Er;Marketing Department
Jin Duo;Marketing Department
Wei Ming;Human Resources Department
Jiang Hua;Human Resources Department
Shen Yue;Human Resources Department
Han Mei;Finance Department
Yang Lin;Finance Department
Zhu Jie;Finance Department
Qin Yu;Cheng Ru Group
Xu Lei;Cheng Ru Group
Lu Fang;Cheng Ru Group
Shi Peng;Cheng Ru Group
Ma Jiaqi;Cheng Ru Group
Li Bin;Operations Department
He Ting;Operations Department
Guo Jing;Operations Department
Lin Hao;Operations Department
Gao Yan;Customer Service Department
Luo Min;Customer Service Department
Tang Xin;Customer Service Department
"""

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.file_path: str | None = None
        self.loaded_at: datetime | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.source_type = "BUILT_IN"
        self.file_path = None
        self.loaded_at = datetime.now()
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department' or 'Name;Department'."""
        users, errors = self._load_from_path(path)
        self.source_type = "CUSTOM_TXT"
        self.file_path = str(path)
        self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        file_path = Path(path)
        if not file_path.is_file():
            return [], [f"File not found: {path}"]
        try:
            text = self._read_text(file_path)
        except OSError as exc:
            return [], [f"Cannot read file {path}: {exc}"]
        return self._parse_lines(text.splitlines())

    @staticmethod
    def _read_text(file_path: Path) -> str:
        raw = file_path.read_bytes()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _parse_lines(lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            content = raw.strip()
            if not content:
                continue
            parts = [part.strip() for part in _SEPARATOR_PATTERN.split(content)]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{content}' "
                    "(expected 'Name,Department' or 'Name;Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is kept."""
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

    def get_group_info(self, users) -> dict[str, int]:
        """Return a mapping of department name to number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
