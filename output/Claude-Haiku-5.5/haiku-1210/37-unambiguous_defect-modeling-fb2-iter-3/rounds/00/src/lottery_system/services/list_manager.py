"""Participant list loading, validation and group extraction."""
from __future__ import annotations

from datetime import datetime

from lottery_system.models import User, normalize

DEFAULT_LIST_LINES = [
    "Chen Qixian,Technology Department",
    "Zhang Wei,Technology Department",
    "Liu Yang,Technology Department",
    "Hu Tao,Technology Department",
    "Li Bin,Product Department",
    "Zhao Min,Product Department",
    "Qian Hao,Product Department",
    "Xu Ling,Product Department",
    "Jin Duo,Marketing Department",
    "Sun Jie,Marketing Department",
    "Zhou Xin,Marketing Department",
    "Wu Fan,Marketing Department",
    "Ma Jiaqi,Operations Department",
    "He Ning,Operations Department",
    "Gao Peng,Operations Department",
    "Lin Xia,Operations Department",
    "Cheng Ru,Cheng Ru Group",
    "Tang Yue,Cheng Ru Group",
    "Feng Lan,Cheng Ru Group",
    "Shen Kai,Cheng Ru Group",
]


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source: str = ""
        self.loading_mode: str = ""
        self.loaded_at: datetime | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.source = "built-in default list"
        self.loading_mode = "default"
        self.loaded_at = datetime.now()
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: name,department."""
        users, errors = self._load_from_path(path)
        self.source = str(path)
        self.loading_mode = "custom"
        self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file, returning valid users and error messages."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            reason = getattr(exc, "strerror", None) or str(exc)
            return [], [f"File Error: cannot read '{path}' ({reason})"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            parts = [part.strip() for part in text.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Line {line_no}: Format Error - expected 'name,department' "
                    f"but got '{text}'"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence kept) and duplicate entries."""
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

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of members per department."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
