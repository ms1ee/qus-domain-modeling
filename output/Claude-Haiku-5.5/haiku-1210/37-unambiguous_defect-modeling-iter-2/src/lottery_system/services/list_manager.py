"""Participant list loading, verification and group extraction."""

from __future__ import annotations

from datetime import datetime

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Li Bin,Technology Department
Zhang Wei,Technology Department
Wang Fang,Technology Department
Liu Yang,Technology Department
Chen Xi,Product Department
Zhao Lei,Product Department
Sun Hao,Product Department
Zhou Ting,Product Department
Wu Qian,Operations Department
Zheng Jie,Operations Department
Feng Lan,Operations Department
Chen Qixian,Cheng Ru Group
Jin Duo,Cheng Ru Group
Ma Jiaqi,Cheng Ru Group
Cheng Ru,Cheng Ru Group
He Yan,Cheng Ru Group
Lin Mu,Cheng Ru Group
Gao Shan,Marketing Department
Xu Ming,Marketing Department
Han Bo,Marketing Department
Song Jing,Finance Department
Tang Rui,Finance Department
Deng Hui,Finance Department
Yuan Kai,Human Resources Department
"""


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self) -> None:
        self.source_type: str | None = None
        self.loading_mode: str | None = None
        self.loaded_at: datetime | None = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.source_type = "default"
        self.loading_mode = "built-in"
        self.loaded_at = datetime.now()
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: Name,Department."""
        users, errors = self._load_from_path(path)
        self.source_type = "custom"
        self.loading_mode = "upload"
        self.loaded_at = datetime.now()
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file. Returns (users, errors)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                content = handle.read()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(content.splitlines())

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(lines, start=1):
            line = raw.lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{line}' "
                    "(expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    # ------------------------------------------------------------------ #
    # Verification and grouping
    # ------------------------------------------------------------------ #
    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into (valid_users, duplicates).

        The first occurrence of a name is valid; later occurrences with the
        same name are reported as duplicates.
        """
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
        """Return a mapping of department name to number of people."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
