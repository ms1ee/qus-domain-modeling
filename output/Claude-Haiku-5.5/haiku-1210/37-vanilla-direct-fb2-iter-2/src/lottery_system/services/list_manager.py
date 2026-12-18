"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
Li Bin,Product Department
Zhao Liu,Product Department
Sun Qi,Product Department
Chen Qixian,Marketing Department
Zhou Ba,Marketing Department
Wu Jiu,Marketing Department
Jin Duo,Operations Department
Zheng Shi,Operations Department
Feng Yi,Operations Department
Ma Jiaqi,Finance Department
Chu Er,Finance Department
Wei San,Finance Department
Jiang Si,Human Resources Department
Shen Wu,Human Resources Department
Han Liu,Cheng Ru Group
Yang Qi,Cheng Ru Group
Zhu Ba,Cheng Ru Group
Qin Jiu,Cheng Ru Group
Xu Shi,Cheng Ru Group
Kong Yi,Administration Department
Cao Er,Administration Department
"""


class ListManager:
    """Loads and verifies participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each line: 'Name,Department Group'."""
        if not path or not path.lower().endswith(".txt"):
            return [], [f"File Error: '{path}' is not a .txt file"]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read and parse a txt file, returning users and error messages."""
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        text = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            return [], ["File Error: unsupported encoding (use UTF-8 or GBK)"]

        return self._parse_lines(text.splitlines())

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse raw lines into users, collecting format errors by line number."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence kept) and duplicates."""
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

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department group name to number of people."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
