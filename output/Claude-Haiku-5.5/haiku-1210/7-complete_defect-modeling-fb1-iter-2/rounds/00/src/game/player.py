"""Player model and player management."""

import time
from dataclasses import dataclass

MAX_NAME_LENGTH = 20


@dataclass
class Player:
    player_id: str
    name: str
    created_at: float = 0.0


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player with an auto-generated ID. Returns Player or None on failure."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        player_id = "P%04d" % self.db.next_player_number()
        created_at = time.time()
        if not self.db.insert_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def get_player(self, player_id):
        return self._to_player(self.db.get_player(player_id))

    def list_players(self):
        return [self._to_player(row) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    @staticmethod
    def _to_player(row):
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])
