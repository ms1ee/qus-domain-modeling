"""Player profile management."""

import time

MAX_NAME_LENGTH = 20
MAX_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a new player profile. Returns None for an invalid name or when
        the maximum of 10 stored profiles has already been reached."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db_manager.list_players()) >= MAX_PROFILES:
            return None
        player_id = self.db_manager.create_player(name, int(time.time()))
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["id"], row["name"])

    def list_players(self):
        return [Player(r["id"], r["name"]) for r in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
