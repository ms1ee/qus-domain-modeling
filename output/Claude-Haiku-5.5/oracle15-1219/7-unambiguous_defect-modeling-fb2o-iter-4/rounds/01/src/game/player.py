"""Player profiles and player management."""

import time
import uuid

from utils.config import DEFAULT_MAX_PLAYER_PROFILES

MAX_NAME_LENGTH = 12
DEFAULT_LEVEL = 1


class Player:
    """A registered player profile."""

    def __init__(self, player_id, name, level=DEFAULT_LEVEL):
        self.player_id = player_id
        self.name = name
        self.level = level

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, lists and deletes player profiles, respecting the profile limit."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def max_profiles(self):
        if self.config is not None:
            return self.config.get_max_player_profiles()
        return DEFAULT_MAX_PLAYER_PROFILES

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles():
            return None
        if self.db.player_name_exists(name):
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db.insert_player(player_id, name, DEFAULT_LEVEL, time.time())
        return Player(player_id, name, DEFAULT_LEVEL)

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["level"])
                for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["level"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def set_level(self, player_id, level):
        return self.db.update_player_level(player_id, level)
