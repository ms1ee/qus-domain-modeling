"""Player model and player profile management."""

import time
import uuid

MAX_PLAYER_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles (at most MAX_PLAYER_PROFILES stored)."""

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def _new_player_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if self.db_manager.get_player(candidate) is None:
                return candidate

    def create_player(self, name):
        """Create a player with an auto-generated ID.
        Returns None for an invalid name or when the profile limit is reached."""
        if not isinstance(name, str):
            return None
        clean = name.strip()
        if not clean or len(clean) > self.MAX_NAME_LENGTH:
            return None
        if len(self.db_manager.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self._new_player_id()
        created_at = time.time()
        self.db_manager.insert_player(player_id, clean, created_at)
        return Player(player_id, clean, created_at)

    def get_player(self, player_id):
        row = self.db_manager.get_player(str(player_id))
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [
            Player(row["player_id"], row["name"], row["created_at"])
            for row in self.db_manager.list_players()
        ]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(str(player_id))
