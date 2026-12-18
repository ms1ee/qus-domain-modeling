"""Player profiles and player ID management."""

import time
import uuid

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, looks up and deletes player profiles stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _generate_id(self):
        while True:
            player_id = "P" + uuid.uuid4().hex[:6].upper()
            if self.db.get_player(player_id) is None:
                return player_id

    def create_player(self, name):
        """Create a new player with a fresh ID.
        Returns None for invalid names or when the 10-profile limit is reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self._generate_id()
        self.db.add_player(player_id, name, time.time())
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
