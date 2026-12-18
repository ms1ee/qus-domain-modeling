"""Participant list loading, validation and group extraction."""

from lottery_system.models import User

DEFAULT_LIST_LINES = [
    "Zhang San,Technology Department",
    "Wang Wei,Technology Department",
    "Ma Jiaqi,Technology Department",
    "Liu Yang,Product Department",
    "Li Bin,Product Department",
    "Sun Hao,Product Department",
    "Xiao Cheng,Cheng Ru Group",
    "Zhou Min,Cheng Ru Group",
    "Wu Tao,Cheng Ru Group",
    "Xu Lei,Cheng Ru Group",
    "Jin Duo,Marketing Department",
    "He Ning,Marketing Department",
    "Gao Lan,Marketing Department",
    "Chen Qixian,Finance Department",
    "Lin Jie,Finance Department",
    "Zheng Yu,Finance Department",
    "Huang Mei,Human Resources Department",
    "Luo Feng,Human Resources Department",
    "Song Ya,Human Resources Department",
]


class ListManager:
    """Loads and validates participant lists."""

    def load_default_list(self) -> tuple[list[User], list[str]]:
        """Load the built-in team building list."""
        return self._process(DEFAULT_LIST_LINES)

    def load_custom_list(self, path: str) -> tuple[list[User], list[str]]:
        """Load a custom txt list from the given path ("Name,Department Group" per line)."""
        return self._load_from_path(path)

    def _load_from_path(self, path: str) -> tuple[list[User], list[str]]:
        """Read a txt file and parse it into users and error messages."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}' ({exc})"]
        return self._process(lines)

    def _process(self, lines: list[str]) -> tuple[list[User], list[str]]:
        """Parse lines into users.

        Format-invalid lines are excluded from the returned users and reported
        as "Format Error at Line N". Duplicate names are kept in the returned
        users (so they can be removed later with validate_users) and reported
        as "Duplicate Error at Line N".
        """
        users: list[User] = []
        errors: list[str] = []
        seen: set[str] = set()

        for line_number, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            parts = text.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error at Line {line_number}: '{text}' "
                    f"(expected 'Name,Department Group')"
                )
                continue
            user = User(parts[0].strip(), parts[1].strip())
            key = user.name.casefold()
            if key in seen:
                errors.append(
                    f"Duplicate Error at Line {line_number}: '{user.name}' "
                    f"already appears earlier in the list"
                )
            else:
                seen.add(key)
            users.append(user)

        return users, errors

    def validate_users(self, users: list[User]) -> tuple[list[User], list[User]]:
        """Split users into valid (first occurrence kept) and duplicate entries."""
        seen: set[str] = set()
        valid: list[User] = []
        duplicates: list[User] = []
        for user in users:
            key = user.name.strip().casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid.append(user)
        return valid, duplicates

    def get_group_info(self, users: list[User]) -> dict[str, int]:
        """Return the number of members in each department group."""
        counts: dict[str, int] = {}
        for user in users:
            counts[user.department] = counts.get(user.department, 0) + 1
        return counts
