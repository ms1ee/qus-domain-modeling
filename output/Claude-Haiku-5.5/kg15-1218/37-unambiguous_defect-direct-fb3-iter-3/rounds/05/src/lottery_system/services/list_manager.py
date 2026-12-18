import os

from lottery_system.models import User


DEFAULT_LIST_TEXT = """\
# Built-in team building list. Format: Name,Department
Li Bin,Technology Department
Chen Qixian,Product Department
Jin Duo,Cheng Ru Group
Ma Jiaqi,Cheng Ru Group
Zhang Wei,Technology Department
Wang Fang,Product Department
Liu Yang,Marketing Department
Zhao Min,Cheng Ru Group
Sun Hao,Operations Department
Zhou Lei,Marketing Department
Wu Jing,Technology Department
Zheng Xin,Product Department
Feng Tao,Cheng Ru Group
Chen Lu,Operations Department
Han Mei,Marketing Department
Xu Bo,Technology Department
Gao Yue,Product Department
Lin Na,Operations Department
"""


class ListManager:
    """Loads, verifies and summarizes participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path."""
        if not path or not os.path.isfile(path):
            return [], [f"File Error: file not found: {path}"]
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it line by line."""
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse 'Name,Department' lines. Blank and '#' comment lines are skipped."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "," in line:
                parts = [p.strip() for p in line.split(",")]
            elif "\t" in line:
                parts = [p.strip() for p in line.split("\t")]
            else:
                parts = [line]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' (expected 'Name,Department')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users (first occurrence) and duplicate entries."""
        valid: list[User] = []
        duplicates: list[User] = []
        seen_names: set[str] = set()
        for user in users:
            if user.name in seen_names:
                duplicates.append(user)
            else:
                seen_names.add(user.name)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of people in each department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
