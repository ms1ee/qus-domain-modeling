"""Player profile model and management."""
import time

MAX_STORED_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes player profiles backed by the database.

    At most MAX_STORED_PROFILES (10) profiles are stored; once full, creation
    returns None until a profile is deleted.
    """

    MAX_NAME_LENGTH = 12

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a new player ID. Returns None if the name is invalid, already used,
        or the profile store already holds MAX_STORED_PROFILES profiles."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_STORED_PROFILES:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = self._next_player_id()
        if not self.db.add_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def _next_player_id(self):
        number = self.db.count_players() + 1
        while self.db.get_player(f"P{number:04d}") is not None:
            number += 1
        return f"P{number:04d}"

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def player_count(self):
        return self.db.count_players()
