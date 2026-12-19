"""Participant list loading, validation and department group extraction."""

from lottery_system.models import User


DEFAULT_PARTICIPANT_LINES = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Sun Qi,Technology Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Product Department",
    "Zheng Shi,Product Department",
    "Feng Yi,Product Department",
    "Cheng Ru,Cheng Ru Group",
    "Xu Hao,Cheng Ru Group",
    "Lin Mei,Cheng Ru Group",
    "Gao Ping,Cheng Ru Group",
    "Chen Qixian,Marketing Department",
    "Liu Yang,Marketing Department",
    "Hu Jun,Marketing Department",
    "Jin Duo,Operations Department",
    "Ma Jiaqi,Operations Department",
    "Qian Hui,Operations Department",
    "Li Bin,Finance Department",
    "Guo Lei,Finance Department",
    "He Xin,Finance Department",
]


class ListManager:
    """Loads, validates and analyses participant lists."""

    def __init__(self):
        self.source = ""
        self.load_mode = ""
        self.file_path = ""
        self.is_valid = False
        self.users = []

    def load_default_list(self):
        """Load the built-in team building list.

        Returns (valid_users, error_messages).
        """
        users, errors = self._parse_lines(DEFAULT_PARTICIPANT_LINES)
        return self._finalize(users, errors, "built-in default list", "default", "")

    def load_custom_list(self, path):
        """Load a custom txt list (each line: "Name,Department Group").

        Returns (valid_users, error_messages).
        """
        users, errors = self._load_from_path(path)
        return self._finalize(users, errors, "custom uploaded list", "custom", path)

    def _load_from_path(self, path):
        """Read and parse a txt file.

        Returns (parsed_users, error_messages). Duplicates are NOT removed here.
        """
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                text = handle.read()
        except FileNotFoundError:
            return [], [f"File Error: file not found: {path}"]
        except (OSError, UnicodeDecodeError) as exc:
            return [], [f"File Error: cannot read '{path}': {exc}"]
        return self._parse_lines(text.splitlines())

    def validate_users(self, users):
        """Remove duplicate names.

        Returns (valid_users, duplicates). The first occurrence of a name is kept
        as valid; later occurrences are reported as duplicates.
        """
        seen = set()
        valid_users = []
        duplicates = []
        for user in users:
            key = user.name.casefold()
            if key in seen:
                duplicates.append(user)
            else:
                seen.add(key)
                valid_users.append(user)
        return valid_users, duplicates

    def get_group_info(self, users):
        """Return a dict mapping department group name to member count."""
        info = {}
        for user in users:
            info[user.department] = info.get(user.department, 0) + 1
        return info

    # ------------------------------------------------------------------ helpers

    def _parse_lines(self, lines):
        """Parse "Name,Department Group" lines.

        Returns (users, error_messages). Blank lines are ignored.
        """
        users = []
        errors = []
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                errors.append(
                    f"Format Error: Line {line_no} '{line}' "
                    f"- expected 'Name,Department Group'"
                )
                continue
            users.append(User(parts[0].strip(), parts[1].strip()))
        return users, errors

    def _finalize(self, users, errors, source, load_mode, file_path):
        valid_users, duplicates = self.validate_users(users)
        messages = list(errors)
        for dup in duplicates:
            messages.append(
                f"Duplicate Error: '{dup.name}' ({dup.department}) appears more than once; "
                f"extra entry ignored"
            )
        self.source = source
        self.load_mode = load_mode
        self.file_path = file_path
        self.is_valid = len(valid_users) > 0
        self.users = valid_users
        return valid_users, messages
