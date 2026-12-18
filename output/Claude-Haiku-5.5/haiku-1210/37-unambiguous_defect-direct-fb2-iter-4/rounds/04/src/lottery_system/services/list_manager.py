"""Participant list loading, validation and group extraction."""

import os

from lottery_system.models import User, normalize_text

FORMAT_HINT = "Name,Department"

DEFAULT_LIST_LINES = [
    "Zhang Wei,Technology Department",
    "Liu Yang,Technology Department",
    "Wang Fang,Technology Department",
    "Chen Jie,Technology Department",
    "Li Na,Product Department",
    "Zhao Lei,Product Department",
    "Sun Hao,Product Department",
    "Zhou Min,Product Department",
    "Wu Qiang,Marketing Department",
    "Zheng Xin,Marketing Department",
    "Feng Yu,Marketing Department",
    "Han Bo,Marketing Department",
    "Cheng Ru,Cheng Ru Group",
    "Xu Ming,Cheng Ru Group",
    "Gao Ping,Cheng Ru Group",
    "Lin Xiao,Cheng Ru Group",
    "Hu Tao,Cheng Ru Group",
    "Ma Li,Finance Department",
    "Guo Jing,Finance Department",
    "Chen Qixian,Operations Department",
    "Jin Duo,Operations Department",
    "Ma Jiaqi,Operations Department",
    "Li Bin,Operations Department",
]


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each non-empty line is 'Name,Department'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file, returning valid users and error messages."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse raw lines into users, collecting format errors per line."""
        users: list[User] = []
        errors: list[str] = []
        for number, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = [part.strip() for part in text.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {number}: '{text}' "
                    f"(expected format: {FORMAT_HINT})"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid unique users (first occurrence kept) and duplicates."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = normalize_text(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to number of people, sorted by department."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0]))
