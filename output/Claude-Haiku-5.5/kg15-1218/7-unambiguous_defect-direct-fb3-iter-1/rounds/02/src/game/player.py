"""Player profile management."""

import time

from utils.config import MAX_NAME_LENGTH, MAX_PLAYERS


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if rejected.
        An already existing name returns the existing profile."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        existing = self.db.query_one(
            "SELECT player_id, name FROM players WHERE name = ?", (name,))
        if existing is not None:
            return Player(existing["player_id"], existing["name"])
        if self.db.count_players() >= self.max_players:
            return None
        player_id = self.db.insert_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]
