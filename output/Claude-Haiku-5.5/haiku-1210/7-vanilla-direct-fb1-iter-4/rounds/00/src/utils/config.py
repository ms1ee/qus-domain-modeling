"""Persistent system configuration and unfinished-battle state."""
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle.db")
VALID_BOARD_STYLES = ("compact", "standard", "expanded")


def _default_state():
    return {"board_style": "standard", "unfinished_battle": None}


class ConfigManager:
    """Stores display settings and the state of the last unfinished battle."""

    def __init__(self, config_path=None, db_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.db_path = db_path or DEFAULT_DB_PATH
        self._state = self._load()

    def _load(self):
        state = _default_state()
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in state:
                    if key in data:
                        state[key] = data[key]
        except (OSError, ValueError):
            pass
        if state["board_style"] not in VALID_BOARD_STYLES:
            state["board_style"] = "standard"
        return state

    def _save(self):
        folder = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(folder, exist_ok=True)
        tmp_path = self.config_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self._state, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.config_path)

    def get_board_style(self):
        return self._state.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self._state["board_style"] = style
        self._save()
        return True

    def get_db_path(self):
        return self.db_path

    def save_unfinished_battle(self, info):
        """Record the battle that is currently in progress or was paused."""
        self._state["unfinished_battle"] = dict(info)
        self._save()

    def load_unfinished_battle(self):
        battle = self._state.get("unfinished_battle")
        return dict(battle) if isinstance(battle, dict) else None

    def clear_unfinished_battle(self):
        self._state["unfinished_battle"] = None
        self._save()

    def reset_to_defaults(self):
        self._state = _default_state()
        self._save()
