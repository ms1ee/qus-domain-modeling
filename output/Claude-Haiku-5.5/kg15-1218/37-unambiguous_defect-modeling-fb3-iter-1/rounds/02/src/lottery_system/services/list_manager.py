from __future__ import annotations

import os

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Li Bin,Technology Department",
    "Zhang Wei,Technology Department",
    "Wang Lei,Technology Department",
    "Liu Yang,Technology Department",
    "Chen Qixian,Product Department",
    "Zhao Min,Product Department",
    "Sun Hao,Product Department",
    "Zhou Ting,Product Department",
    "Jin Duo,Cheng Ru group",
    "Ma Jiaqi,Cheng Ru group",
    "Xu Ran,Cheng Ru group",
    "Hu Fang,Cheng Ru group",
    "Gao Jie,Marketing Department",
    "Lin Xia,Marketing Department",
    "He Peng,Marketing Department",
    "Guo Yan,Marketing Department",
    "Luo Qiang,Operations Department",
    "Song Mei,Operations Department",
    "Tang Yu,Operations Department",
    "Feng Lei,Operations Department",
    "Han Bing,Finance Department",
    "Cao Li,Finance Department",
    "Deng Hui,Finance Department",
    "Xie Jun,Finance Department",
]


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def __init__(self) -> None:
        self.load_mode: str | None = None
        self.source_file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        self.load_mode = "default"
        self.source_file_path = None
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.is_valid = not errors
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        self.load_mode = "custom"
        self.source_file_path = path
        users, errors = self._load_from_path(path)
        self.is_valid = not errors
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file with one 'Name,Department' entry per line."""
        if not os.path.isfile(path):
            return [], [f"File Error - file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error - cannot read '{path}': {exc}"]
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
                    f"Line {line_no}: Format Error - '{text}' "
                    f"(expected format: Name,Department)"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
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

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
