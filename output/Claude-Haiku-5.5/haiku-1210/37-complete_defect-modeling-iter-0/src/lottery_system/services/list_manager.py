"""Participant list loading, validation and group extraction."""
from __future__ import annotations

from lottery_system.common import normalize
from lottery_system.models import User

DEFAULT_LIST_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Qian Qi,Technology Department",
    "Sun Ba,Product Department",
    "Zhou Jiu,Product Department",
    "Wu Shi,Product Department",
    "Zheng Shiyi,Product Department",
    "Feng Shier,Product Department",
    "Chen Shisan,Marketing Department",
    "Chu Shisi,Marketing Department",
    "Wei Shiwu,Marketing Department",
    "Jiang Shiliu,Marketing Department",
    "Shen Shiqi,Marketing Department",
    "Han Shiba,Finance Department",
    "Yang Shijiu,Finance Department",
    "Zhu Ershi,Finance Department",
    "Qin Ershiyi,Finance Department",
    "Xu Ershier,Human Resources Department",
    "He Ershisan,Human Resources Department",
    "Lv Ershisi,Human Resources Department",
    "Shi Ershiwu,Cheng Ru Group",
    "Zhang Ershiliu,Cheng Ru Group",
    "Kong Ershiqi,Cheng Ru Group",
    "Cao Ershiba,Cheng Ru Group",
]


def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
    """Parse 'Name,Department' lines. Blank lines are skipped."""
    users: list[User] = []
    errors: list[str] = []
    for line_no, raw in enumerate(lines, start=1):
        content = raw.strip()
        if not content:
            continue
        parts = content.split(",")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            errors.append(
                f"Line {line_no}: Format Error - expected 'Name,Department', "
                f"got '{content}'"
            )
            continue
        name = " ".join(parts[0].split())
        department = " ".join(parts[1].split())
        users.append(User(name=name, department=department))
    return users, errors


class ListManager:
    """Loads participant lists and extracts department group information."""

    def __init__(self) -> None:
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.is_valid: bool = False

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = _parse_lines(DEFAULT_LIST_LINES)
        self.source_mode = "default"
        self.file_path = None
        self.is_valid = bool(users) and not errors
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        path_text = str(path).strip()
        if not path_text.lower().endswith(".txt"):
            self.is_valid = False
            return [], [f"File Error: '{path_text}' is not a .txt file"]
        users, errors = self._load_from_path(path_text)
        self.source_mode = "custom"
        self.file_path = path_text
        self.is_valid = bool(users) and not errors
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: '{path}'"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return _parse_lines(lines)

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Keep the first occurrence of each name; report later duplicates."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))
