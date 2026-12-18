"""Player profiles and player management (max 10 profiles)."""

import sqlite3


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, lists, fetches and deletes player profiles."""

    MAX_PLAYERS = 10
    MAX_NAME_LENGTH = 12

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if invalid, duplicate or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db_manager.get_player_count() >= self.MAX_PLAYERS:
            return None
        try:
            player_id = self.db_manager.add_player(name)
        except sqlite3.IntegrityError:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        record = self.db_manager.get_player(player_id)
        if record is None:
            return None
        return Player(record["player_id"], record["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db_manager.get_players()]
