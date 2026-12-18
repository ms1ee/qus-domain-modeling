"""Participant list loading, validation and group extraction."""

from lottery_system.models import User

FORMAT_HINT = "Name,Department Group"

DEFAULT_LIST_LINES = [
    "Chen Qixian,Human Resources Department",
    "Jin Duo,Marketing Department",
    "Ma Jiaqi,Operations Department",
    "Li Bin,Product Department",
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Cheng Ru Group",
    "Wu Jiu,Cheng Ru Group",
    "Zheng Shi,Cheng Ru Group",
    "Feng Yi,Cheng Ru Group",
    "Chu Er,Marketing Department",
    "Wei San,Marketing Department",
    "Jiang Si,Operations Department",
    "Shen Wu,Operations Department",
    "Han Liu,Finance Department",
    "Yang Qi,Finance Department",
    "Zhu Ba,Customer Service Department",
]


class ListManager:
    """Loads and verifies participant lists."""

    def __init__(self):
        self.load_mode: str | None = None
        self.source_file_path: str | None = None

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in default team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_LINES)
        self.load_mode = "default"
        self.source_file_path = None
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        users, errors = self._load_from_path(path)
        self.load_mode = "custom"
        self.source_file_path = str(path)
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = text.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{text}' "
                    f"(expected '{FORMAT_HINT}')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicate entries."""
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

    def get_group_info(self, users) -> dict[str, int]:
        """Return the number of members per department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
