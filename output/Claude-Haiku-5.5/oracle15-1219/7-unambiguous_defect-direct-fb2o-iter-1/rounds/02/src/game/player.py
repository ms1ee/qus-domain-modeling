"""Player profiles and player management."""

import time

MAX_NAME_LENGTH = 12
MAX_PLAYERS = 100


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid,
        duplicated, or the player limit has been reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH or any(ch.isspace() for ch in name):
            return None
        if self.db.count_players() >= self.max_players:
            return None
        player_id = self.db.insert_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        """Delete a player. Returns False if missing or still in an unfinished battle."""
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.get_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
