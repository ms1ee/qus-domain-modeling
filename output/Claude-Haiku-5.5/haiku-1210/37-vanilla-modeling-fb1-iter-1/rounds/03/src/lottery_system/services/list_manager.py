"""Participant list loading, validation and group extraction."""

from lottery_system.default_data import DEFAULT_PARTICIPANT_LINES
from lottery_system.models import User


class ListManager:
    """Loads and validates participant lists."""

    def __init__(self):
        self.loadMode = None
        self.sourceFilePath = None
        self.status = "not_loaded"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users, errors = self._parse_lines(DEFAULT_PARTICIPANT_LINES)
        self.loadMode = "default"
        self.sourceFilePath = None
        self.status = "loaded"
        return users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        users, errors = self._load_from_path(path)
        self.loadMode = "custom"
        self.sourceFilePath = str(path)
        self.status = "loaded" if users else "failed"
        return users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for lineno, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = text.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {lineno}: '{text}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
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

    def get_group_info(self, users) -> dict:
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
