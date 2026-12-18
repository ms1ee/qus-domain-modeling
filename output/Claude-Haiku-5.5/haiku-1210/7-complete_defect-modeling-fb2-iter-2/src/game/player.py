"""Player model and player management."""

import time


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    MAX_NAME_LENGTH = 20
    MAX_PLAYER_PROFILES = 10

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid, already taken,
        or the maximum number of player profiles has been reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= self.MAX_PLAYER_PROFILES:
            return None
        player_id = self.db.add_player(name, time.time())
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
