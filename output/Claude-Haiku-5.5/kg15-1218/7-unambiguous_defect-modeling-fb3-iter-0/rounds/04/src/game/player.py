"""Player profiles and profile management."""

import time
import uuid

MAX_NAME_LENGTH = 32
DEFAULT_MAX_PROFILES = 50


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def _max_profiles(self):
        if self.config is not None:
            return self.config.get_max_player_profiles()
        return DEFAULT_MAX_PROFILES

    def create_player(self, name):
        """Create a profile. Returns Player, or None if invalid, duplicate or full."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self._max_profiles():
            return None
        if any(row["name"] == name for row in self.db.list_players()):
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db.insert_player(player_id, name, time.time())
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
