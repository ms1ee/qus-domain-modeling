"""Player profile model and management."""

import time
import uuid

MAX_NAME_LENGTH = 12
DEFAULT_MAX_PLAYER_PROFILES = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config_manager = config_manager

    def _max_profiles(self):
        if self.config_manager is None:
            return DEFAULT_MAX_PLAYER_PROFILES
        return self.config_manager.get_max_player_profiles()

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if invalid or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self._max_profiles():
            return None
        player_id = None
        for _ in range(10):
            candidate = "P" + uuid.uuid4().hex[:8].upper()
            if self.db.get_player(candidate) is None:
                player_id = candidate
                break
        if player_id is None:
            return None
        created_at = time.time()
        self.db.insert_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["created_at"])
                for row in self.db.list_players()]
