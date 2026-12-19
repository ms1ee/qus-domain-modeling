"""Participant list loading, validation and group extraction."""

from __future__ import annotations

from lottery_system.models import User


DEFAULT_USER_DATA: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Wang Hao", "Technology Department"),
    ("Zhang Yue", "Technology Department"),
    ("Liu Tao", "Technology Department"),
    ("Sun Lei", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Zhou Ning", "Product Department"),
    ("Wu Fan", "Product Department"),
    ("Xu Mei", "Product Department"),
    ("He Jing", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Gao Yang", "Cheng Ru Group"),
    ("Lin Xiao", "Cheng Ru Group"),
    ("Luo Peng", "Cheng Ru Group"),
    ("Song Ting", "Cheng Ru Group"),
    ("Li Bin", "Operations Department"),
    ("Zheng Hui", "Operations Department"),
    ("Xie Ran", "Operations Department"),
    ("Han Bo", "Operations Department"),
    ("Tang Yi", "Operations Department"),
    ("Feng Qian", "Finance Department"),
    ("Cao Lin", "Finance Department"),
    ("Deng Rui", "Finance Department"),
    ("Peng Hao", "Finance Department"),
    ("Yuan Ke", "Finance Department"),
]


def _normalize(text: str) -> str:
    return " ".join(str(text).split()).casefold()


class ListManager:
    """Loads and verifies participant lists.

    Custom txt file format: one participant per line, "Name,Department".
    Blank lines are ignored; an optional header line "name,department" is skipped.
    """

    HEADER_TOKEN = "name,department"

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_USER_DATA]
        return users, []

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            return [], [f"File not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"Unable to read file {path}: {exc}"]

        users: list[User] = []
        errors: list[str] = []
        first_content_line = True

        for line_number, raw in enumerate(lines, start=1):
            # Accept full-width comma as well as ASCII comma.
            text = raw.replace("\uff0c", ",").strip()
            if not text:
                continue

            if first_content_line:
                first_content_line = False
                if text.replace(" ", "").casefold() == self.HEADER_TOKEN:
                    continue

            parts = [part.strip() for part in text.split(",")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                errors.append(
                    f"Format Error at Line {line_number}: '{raw.strip()}' "
                    f"(expected 'Name,Department')"
                )
                continue

            users.append(User(name=parts[0], department=parts[1]))

        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates).

        The first occurrence of each name is kept as valid; later occurrences
        of the same name are reported as duplicates.
        """
        seen: set[str] = set()
        valid_users: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = _normalize(user.name)
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
