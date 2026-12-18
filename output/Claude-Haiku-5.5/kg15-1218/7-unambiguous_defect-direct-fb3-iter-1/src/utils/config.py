"""System configuration: board display style, storage locations and limits."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
MAX_PLAYERS = 100
MAX_NAME_LENGTH = 32
CACHE_INTERVAL = 5
DEFAULT_RANKING_DAYS = 7


def default_data_dir():
    project_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    return os.path.join(project_root, "data")


class ConfigManager:
    """Holds runtime settings. Construction only reads an existing config file."""

    def __init__(self, data_dir=None):
        self.data_dir = data_dir or default_data_dir()
        self.config_file = os.path.join(self.data_dir, "config.json")
        self.db_file = os.path.join(self.data_dir, "battle_records.db")
        self.export_dir = os.path.join(self.data_dir, "exports")
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_players = MAX_PLAYERS
        self.cache_interval = CACHE_INTERVAL
        self.load()

    def load(self):
        if not os.path.isfile(self.config_file):
            return False
        try:
            with open(self.config_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.board_style = style
        return True

    def save(self):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.config_file, "w", encoding="utf-8") as fh:
            json.dump({"board_style": self.board_style}, fh,
                      ensure_ascii=False, indent=2)

    def get_board_style(self):
        return self.board_style

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        try:
            self.save()
        except OSError:
            pass
        return True

    def cycle_board_style(self):
        index = BOARD_STYLES.index(self.board_style)
        new_style = BOARD_STYLES[(index + 1) % len(BOARD_STYLES)]
        self.set_board_style(new_style)
        return new_style

    def reset_to_default(self):
        self.board_style = DEFAULT_BOARD_STYLE
        try:
            if os.path.isfile(self.config_file):
                os.remove(self.config_file)
        except OSError:
            pass

    def get_db_path(self):
        return self.db_file
