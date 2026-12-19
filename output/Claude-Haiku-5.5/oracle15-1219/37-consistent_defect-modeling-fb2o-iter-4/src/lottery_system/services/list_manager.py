"""Participant list loading, validation and group information."""

from __future__ import annotations

import re

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San;Technology Department
Li Si;Technology Department
Wang Wu;Technology Department
Zhao Liu;Technology Department
Qian Qi;Technology Department
Sun Ba;Technology Department
Zhou Jiu;Product Department
Wu Shi;Product Department
Zheng Yi;Product Department
Feng Er;Product Department
Chu San;Product Department
Wei Si;Marketing Department
Jiang Wu;Marketing Department
Shen Liu;Marketing Department
Han Qi;Marketing Department
Yang Ba;Operations Department
Zhu Jiu;Operations Department
Qin Shi;Operations Department
Xiao Yi;Operations Department
Kong Er;Operations Department
Cao San;Finance Department
Peng Si;Finance Department
Lv Wu;Finance Department
Ding Liu;Finance Department
Chen Qixian;Administration Department
Jin Duo;Human Resources Department
Ma Jiaqi;Administration Department
Li Bin;Finance Department
Han Mei;Cheng Ru group
Lu Yan;Cheng Ru group
Tang Hao;Cheng Ru group
Xu Ming;Cheng Ru group
Gao Lei;Cheng Ru group
Yan Fei;Cheng Ru group
Liu Yun;Cheng Ru group
"""

_SEPARATOR_PATTERN = re.compile(r"[,;]")


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def __init__(self) -> None:
        self.current_users: list[User] = []

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.current_users = list(users)
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        self.current_users = list(users)
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except OSError as exc:
            reason = exc.strerror or str(exc)
            return [], [f"File Error: cannot read '{path}' ({reason})"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _SEPARATOR_PATTERN.split(line)
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department' or 'Name;Department')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is valid;
        later occurrences with the same name are reported as duplicates."""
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

    def get_group_info(self, users) -> dict:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
