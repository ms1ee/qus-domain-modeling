"""Participant list loading, validation and group statistics."""

from datetime import datetime
from typing import Dict, List, Optional, Tuple

from lottery_system.models import User


DEFAULT_LIST_LINES: List[str] = [
    "Chen Qixian,Operations Department",
    "Jin Duo,Marketing Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Li Bin,Product Department",
    "Wang Lei,Cheng Ru Group",
    "Zhao Min,Cheng Ru Group",
    "Sun Hao,Cheng Ru Group",
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Yang Lin,Technology Department",
    "Zhou Wu,Product Department",
    "Wu Qian,Product Department",
    "Zheng Yu,Marketing Department",
    "Gao Yan,Marketing Department",
    "Feng Jie,HR Department",
    "Chu Hang,HR Department",
    "Wei Ning,Operations Department",
    "Lu Fan,Operations Department",
    "Shen Yi,Finance Department",
    "Han Mei,Finance Department",
]


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self) -> None:
        self.source_type: Optional[str] = None
        self.loaded_at: Optional[datetime] = None
        self.is_valid: bool = False

    def load_default_list(self) -> Tuple[List[User], List[str]]:
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self._mark("default", users)
        return users, errors

    def load_custom_list(self, path: str) -> Tuple[List[User], List[str]]:
        users, errors = self._load_from_path(path)
        self._mark("custom", users)
        return users, errors

    def _load_from_path(self, path: str) -> Tuple[List[User], List[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File not found: {path}"]
        except UnicodeDecodeError as exc:
            return [], [f"Cannot decode file {path} as UTF-8: {exc}"]
        except OSError as exc:
            return [], [f"Cannot read file {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: List[str]) -> Tuple[List[User], List[str]]:
        users: List[User] = []
        errors: List[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - '{line}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: List[User]) -> Tuple[List[User], List[User]]:
        """Return (valid_users, duplicates). The first occurrence of a name is valid;
        later occurrences with the same name are reported as duplicates."""
        seen = set()
        valid: List[User] = []
        duplicates: List[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: List[User]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items()))

    def _mark(self, source_type: str, users: List[User]) -> None:
        self.source_type = source_type
        self.loaded_at = datetime.now()
        self.is_valid = len(users) > 0
