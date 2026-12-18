"""Participant list loading, validation and group extraction."""
import os
from datetime import datetime

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
# Built-in team building list. Format per line: name,department
Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Cheng Ru group
Li Bin,Marketing Department
Zhang Wei,Technology Department
Wang Fang,Product Department
Liu Yang,Cheng Ru group
Zhao Min,Human Resources
Sun Lei,Cheng Ru group
Zhou Jie,Finance Department
Wu Hao,Technology Department
Zheng Ling,Product Department
Feng Tao,Cheng Ru group
Chen Yu,Marketing Department
Yang Xue,Human Resources
Huang Lei,Finance Department
Xu Ming,Technology Department
Hu Jing,Cheng Ru group
Guo Peng,Product Department
Lin Na,Finance Department
He Qiang,Marketing Department
Gao Yan,Cheng Ru group
Luo Tao,Technology Department
Song Mei,Human Resources
"""


class ListManager:
    """Loads participant lists from the built-in default or a custom txt file."""

    def __init__(self):
        self.source_type: str | None = None
        self.loaded_at: datetime | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_text(DEFAULT_LIST_TEXT)
        self._mark("default", users, errors)
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        self._mark("custom", users, errors)
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        if not os.path.isfile(path):
            return [], [f"File Error - file not found: {path}"]
        text = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    text = handle.read()
                break
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                return [], [f"File Error - cannot read {path}: {exc}"]
        if text is None:
            return [], [f"File Error - unsupported file encoding: {path}"]
        return self._parse_text(text)

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates); the first occurrence of a name is valid."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department name to number of members (sorted by name)."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))

    def _parse_text(self, text) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_number, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error - Line {line_number}: '{line}' "
                    f"(expected 'name,department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def _mark(self, source_type, users, errors) -> None:
        self.source_type = source_type
        self.loaded_at = datetime.now()
        self.is_valid = bool(users) and not errors
