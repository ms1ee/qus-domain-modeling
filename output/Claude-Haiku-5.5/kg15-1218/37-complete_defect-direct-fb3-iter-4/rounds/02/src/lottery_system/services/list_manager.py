"""Participant list loading, validation and group extraction."""

from lottery_system.models import User

DEFAULT_USER_RECORDS = [
    ("Zhang San", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Sun Hao", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Qian Lei", "Product Department"),
    ("Zhou Jing", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Zheng Xin", "Marketing Department"),
    ("Feng Yu", "Marketing Department"),
    ("Chu Ming", "Marketing Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Xu Nan", "Cheng Ru Group"),
    ("He Ling", "Cheng Ru Group"),
    ("Lu Bo", "Cheng Ru Group"),
    ("Shi Qiang", "Finance Department"),
    ("Kong Lan", "Finance Department"),
    ("Tang Yi", "Finance Department"),
    ("Chen Qixian", "Management Office"),
    ("Jin Duo", "Management Office"),
    ("Ma Jiaqi", "Management Office"),
    ("Li Bin", "Management Office"),
]

FORMAT_HINT = "expected 'Name,Department Group'"


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        users = [User(name, department) for name, department in DEFAULT_USER_RECORDS]
        return users, []

    def load_custom_list(self, path) -> tuple[list[User], list[str]]:
        return self._load_from_path(path)

    def _load_from_path(self, path) -> tuple[list[User], list[str]]:
        users: list[User] = []
        errors: list[str] = []
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]

        entries_found = 0
        for line_no, raw in enumerate(lines, start=1):
            content = raw.strip()
            if not content:
                continue
            entries_found += 1
            parts = content.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_no}: '{content}' ({FORMAT_HINT})"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))

        if entries_found == 0:
            errors.append("File Error: the file contains no entries.")
        return users, errors

    def validate_users(self, users) -> tuple[list[User], list[User]]:
        """Return (valid_users, duplicates).

        The first occurrence of each name is kept as valid; later occurrences
        with the same name are reported as duplicates.
        """
        valid: list[User] = []
        duplicates: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users) -> dict[str, int]:
        info: dict[str, int] = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info
