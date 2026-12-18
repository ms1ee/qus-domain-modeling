"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_TEXT = """\
Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Technology Department
He Jing,Technology Department
Zhao Liu,Product Department
Sun Qi,Product Department
Zhou Ba,Product Department
Wu Jiu,Marketing Department
Zheng Shi,Marketing Department
Han Mei,Marketing Department
Chen Qixian,Human Resources Department
Song Yu,Human Resources Department
Jin Duo,Finance Department
Xu Lei,Finance Department
Ma Jiaqi,Cheng Ru Group
Liu Yang,Cheng Ru Group
Gao Ming,Cheng Ru Group
Lin Xiao,Cheng Ru Group
Li Bin,Operations Department
Tang Wei,Operations Department
"""


class ListManager:
    """Manages loading and validating the participant list."""

    def __init__(self) -> None:
        self.source_mode: str | None = None
        self.file_path: str | None = None
        self.validation_status: str = "not_loaded"

    # ------------------------------------------------------------------ loading
    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        users, errors = self._parse_lines(DEFAULT_LIST_TEXT.splitlines())
        self.source_mode = "default"
        self.file_path = None
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list uploaded by the user."""
        users, errors = self._load_from_path(path)
        self.source_mode = "custom"
        self.file_path = path
        self.validation_status = "valid" if not errors else "invalid"
        return users, errors

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse each line as 'Name,Department Group'."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read {path}: {exc}"]
        return self._parse_lines(lines)

    @staticmethod
    def _parse_lines(lines: list[str]) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = _split_line(line)
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error on Line {line_no}: '{line}' "
                    "(expected 'Name,Department Group')"
                )
                continue
            users.append(User(name=parts[0], department=parts[1]))
        return users, errors

    # --------------------------------------------------------------- validation
    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid users and duplicates (later occurrences)."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    # ------------------------------------------------------------------ groups
    @staticmethod
    def get_group_info(users: list[User]) -> dict[str, int]:
        """Return a mapping of department name to number of members."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0].casefold()))


def _split_line(line: str) -> list[str]:
    """Split a line on the first ',' or ';' separator (exactly one separator expected)."""
    for sep in (",", ";"):
        if sep in line:
            parts = [part.strip() for part in line.split(sep)]
            return parts
    return [line]
