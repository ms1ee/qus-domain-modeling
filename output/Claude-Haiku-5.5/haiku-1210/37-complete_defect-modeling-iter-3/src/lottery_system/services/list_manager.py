"""Participant list loading, verification and group information."""

from __future__ import annotations

from lottery_system.models import User

DEFAULT_LIST_TEXT = """Zhang San,Technology Department
Li Si,Technology Department
Wang Wu,Cheng Ru group
Zhao Liu,Cheng Ru group
Qian Qi,Cheng Ru group
Sun Ba,Product Department
Zhou Jiu,Product Department
Wu Shi,Product Department
Zheng Shiyi,Product Department
Feng Shier,Marketing Department
Chen Shisan,Marketing Department
Chu Shisi,Marketing Department
Wei Shiwu,Finance Department
Jiang Shiliu,Finance Department
Shen Shiqi,Human Resources Department
Han Shiba,Human Resources Department
Yang Shijiu,Operations Department
Li Bin,Operations Department
Chen Qixian,Finance Department
Jin Duo,Marketing Department
Ma Jiaqi,Human Resources Department
"""


class ListManager:
    """Loads participant lists from the built-in default or a custom txt file."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._parse_lines(DEFAULT_LIST_TEXT.splitlines())

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list where each line is 'Name,Department Group'."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a file and parse its lines into users and error messages."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read file {path}: {exc}"]
        return self._parse_lines(lines)

    def _parse_lines(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse raw text lines. Invalid lines are reported, not returned as users."""
        users: list[User] = []
        errors: list[str] = []
        for line_no, raw in enumerate(lines, start=1):
            content = raw.strip()
            if not content:
                continue
            parts = content.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Line {line_no}: Format Error - expected 'Name,Department Group', "
                    f"got '{content}'"
                )
                continue
            users.append(User(name=parts[0].strip(), department=parts[1].strip()))
        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence) and duplicate (repeated) entries."""
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            if user.name in seen:
                duplicates.append(user)
            else:
                seen.add(user.name)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of people in each department group."""
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
