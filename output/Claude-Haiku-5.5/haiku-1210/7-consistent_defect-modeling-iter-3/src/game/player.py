"""Player profile model and management."""

import time
import uuid


class Player:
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
    """Creates, looks up, lists and deletes player profiles."""

    ID_PREFIX = "P"
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def _generate_player_id(self):
        while True:
            candidate = f"{self.ID_PREFIX}{uuid.uuid4().hex[:6].upper()}"
            if self.db.get_player_row(candidate) is None:
                return candidate

    def create_player(self, name):
        """Create a new player profile. Returns None when the name is invalid."""
        if name is None:
            return None
        name = str(name).strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        player_id = self._generate_player_id()
        self.db.insert_player(player_id, name, time.time())
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_player_rows()]

    def delete_player(self, player_id):
        return self.db.delete_player_row(player_id)
