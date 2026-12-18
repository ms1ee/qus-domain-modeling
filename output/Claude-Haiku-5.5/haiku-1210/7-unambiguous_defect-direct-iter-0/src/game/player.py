"""Player profile management."""
import sqlite3
import time


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    MAX_NAME_LENGTH = 12
    DEFAULT_MAX_PLAYERS = 50

    def __init__(self, db_manager, max_players=DEFAULT_MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid/duplicate/limit reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= self.max_players:
            return None
        try:
            player_id = self.db.create_player(name, int(time.time()))
        except sqlite3.IntegrityError:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["id"], row["name"])

    def list_players(self):
        return [Player(r["id"], r["name"]) for r in self.db.list_players()]

    def count_players(self):
        return len(self.db.list_players())
