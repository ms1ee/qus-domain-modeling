"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_LINES: list[str] = [
    # Technology Department
    "Li Bin,Technology Department",
    "Zhang Wei,Technology Department",
    "Wang Lei,Technology Department",
    "Liu Yang,Technology Department",
    "Sun Hao,Technology Department",
    # Product Department
    "Ma Jiaqi,Product Department",
    "Zhao Min,Product Department",
    "Zhou Jie,Product Department",
    "Wu Ting,Product Department",
    "Xu Fan,Product Department",
    # Cheng Ru Group
    "Chen Qixian,Cheng Ru Group",
    "Jin Duo,Cheng Ru Group",
    "Gao Yun,Cheng Ru Group",
    "Lin Feng,Cheng Ru Group",
    "Hu Xin,Cheng Ru Group",
    # Marketing Department
    "He Qian,Marketing Department",
    "Guo Lan,Marketing Department",
    "Luo Hui,Marketing Department",
    "Tang Yu,Marketing Department",
    "Feng Ye,Marketing Department",
    # Operations Department
    "Han Bo,Operations Department",
    "Cao Rui,Operations Department",
    "Deng Ping,Operations Department",
    "Xiao Meng,Operations Department",
    "Song Ke,Operations Department",
    # Finance Department
    "Yuan Hao,Finance Department",
    "Pan Li,Finance Department",
    "Dong Xue,Finance Department",
    "Ye Chen,Finance Department",
    "Qin Yi,Finance Department",
]


def _parse_lines(lines) -> tuple[list[User], list[str]]:
    """Parse 'Name,Department' lines into users and format error messages.

    Blank lines and lines starting with '#' are ignored.
    """
    users: list[User] = []
    errors: list[str] = []
    for line_no, raw in enumerate(lines, start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        parts = [part.strip() for part in text.split(",")]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            errors.append(
                f"Format Error at Line {line_no}: '{text}' "
                f"(expected format: Name,Department)"
            )
            continue
        users.append(User(name=parts[0], department=parts[1]))
    return users, errors


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def __init__(self):
        pass

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return _parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list in 'Name,Department' line format."""
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return _parse_lines(lines)

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence kept) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict[str, int]:
        """Return department name -> number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
