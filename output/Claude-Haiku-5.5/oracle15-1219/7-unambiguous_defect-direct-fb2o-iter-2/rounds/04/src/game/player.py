"""Player profile management."""

import time

MAX_NAME_LENGTH = 32


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles."""

    DEFAULT_MAX_PLAYERS = 10

    def __init__(self, db_manager, max_players=DEFAULT_MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    @staticmethod
    def is_valid_name(name):
        """A name is valid if it is non-empty, at most 32 characters and has no control characters."""
        if not isinstance(name, str):
            return False
        stripped = name.strip()
        if not stripped or len(stripped) > MAX_NAME_LENGTH:
            return False
        return not any(ord(ch) < 32 or ord(ch) == 127 for ch in stripped)

    def create_player(self, name):
        """Create a player; returns Player, or None if invalid, duplicate or full."""
        if not self.is_valid_name(name):
            return None
        name = name.strip()
        if self.db.count_players() >= self.max_players:
            return None
        player_id = self.db.insert_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.get_players()]

    def delete_player(self, player_id):
        """Delete a player unless they take part in an unfinished battle."""
        if self.db.has_ongoing_game(player_id):
            return False
        return self.db.delete_player(player_id)
