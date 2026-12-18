"""Player model and player ID management."""

import time
import uuid

MAX_NAME_LENGTH = 20


class Player:
    """A player identified by player_id with a display name."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player({self.player_id!r}, {self.name!r})"


class PlayerManager:
    """Creates, looks up and deletes players through the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns the Player, or None if the name is invalid or already used."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db.add_player(player_id, name, time.time())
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
