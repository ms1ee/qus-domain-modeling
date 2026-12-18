"""Player model and player management."""

import sqlite3


class Player:
    """A registered player."""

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
    """Creates, queries and deletes players through the database layer."""

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player; returns Player, or None if the name is empty, too long or duplicated."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        try:
            player_id = self.db.add_player(name)
        except sqlite3.IntegrityError:
            return None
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
