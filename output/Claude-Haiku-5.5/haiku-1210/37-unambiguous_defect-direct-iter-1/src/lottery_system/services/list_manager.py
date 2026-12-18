"""Participant list loading, validation and group extraction."""
from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
# Built-in team building participant list
# Format: Name,Department
Chen Qixian,Technology
Jin Duo,Product
Ma Jiaqi,Operations
Li Bin,Marketing
Cheng Ru,Cheng Ru Group
Wang Lei,Technology
Zhang Wei,Technology
Liu Yang,Technology
Zhao Min,Product
Sun Hao,Product
Zhou Jing,Product
Wu Tao,Cheng Ru Group
Zheng Xin,Cheng Ru Group
Feng Yu,Cheng Ru Group
Chen Lu,Cheng Ru Group
Xu Ming,Marketing
Hu Fang,Marketing
Guo Jie,Finance
He Ting,Finance
Lin Feng,Finance
Gao Yue,Operations
Luo Qiang,Operations
Song Ya,Human Resources
Tang Rui,Human Resources
Han Bo,Administration
"""


class ListManager:
    """Loads, validates and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list. Each valid line is 'Name,Department'."""
        if not str(path).lower().endswith(".txt"):
            return [], [f"Format Error: '{path}' is not a .txt file"]
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it. Invalid lines are reported and excluded."""
        try:
            text = self._read_text(path)
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, ValueError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(text.splitlines())

    @staticmethod
    def _read_text(path) -> str:
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported text encoding, please use UTF-8 or GBK")

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            if "," in text:
                parts = text.split(",")
            elif "\t" in text:
                parts = text.split("\t")
            else:
                parts = [text]
            parts = [part.strip() for part in parts]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error - Line {line_no}: '{text}' (expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users and duplicates.

        The first occurrence of each name (case-insensitive) is kept as valid;
        every later occurrence of the same name is returned as a duplicate.
        """
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = " ".join(user.name.split()).casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return a mapping of department -> number of people, sorted by department name."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0].casefold()))
