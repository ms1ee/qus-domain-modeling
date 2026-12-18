"""Participant list loading, validation and group statistics."""

from collections import Counter

from lottery_system.models import User


DEFAULT_LIST_TEXT = """Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Cheng Ru group
Li Bin,Marketing Department
Zhang San,Technology Department
Li Si,Product Department
Wang Wu,Operations Department
Zhao Liu,Cheng Ru group
Sun Qi,Human Resources Department
Zhou Ba,Technology Department
Wu Jiu,Cheng Ru group
Zheng Shi,Marketing Department
Feng Yi,Product Department
Chu Er,Operations Department
Wei San,Cheng Ru group
Jiang Si,Human Resources Department
Shen Wu,Technology Department
Han Liu,Finance Department
Yang Qi,Finance Department
Zhu Ba,Cheng Ru group
"""


class ListManager:
    """Loads and verifies participant lists."""

    FORMAT_HINT = "expected 'Name,Department Group'"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        valid_users, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_messages(duplicates))
        return valid_users, errors

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        """Load and verify a custom txt list. Invalid entries are excluded from the result."""
        users, errors = self._load_from_path(path)
        valid_users, duplicates = self.validate_users(users)
        errors.extend(self._duplicate_messages(duplicates))
        return valid_users, errors

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        """Read a file and parse each line as 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as file:
                lines = file.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(lines)

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Split users into valid unique users and duplicate entries (later occurrences)."""
        seen_names: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen_names:
                duplicates.append(user)
            else:
                seen_names.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users) -> dict:
        """Return a mapping of department group to number of people, sorted by group name."""
        counts = Counter(user.department for user in users)
        return dict(sorted(counts.items()))

    def _parse_lines(self, lines) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{line}' ({self.FORMAT_HINT})"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    @staticmethod
    def _duplicate_messages(duplicates) -> list[str]:
        return [
            f"Duplicate Name: '{user.name}' ({user.department}) appears more than once and was removed"
            for user in duplicates
        ]
