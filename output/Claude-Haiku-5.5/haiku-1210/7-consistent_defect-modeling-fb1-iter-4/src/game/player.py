"""Player profiles and management."""
import time
import uuid
from dataclasses import dataclass

MAX_PLAYER_PROFILES = 10


@dataclass
class Player:
    player_id: str
    name: str
    created_at: float = 0.0


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database."""

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    @staticmethod
    def _from_row(row):
        return Player(row["player_id"], row["name"], row["created_at"])

    def create_player(self, name):
        """Create a profile with a generated ID.

        Returns None for an invalid name or when the 10-profile store is full.
        """
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > self.MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYER_PROFILES:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        while self.db.get_player(player_id) is not None:
            player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        self.db.add_player(player_id, cleaned, created_at)
        return Player(player_id, cleaned, created_at)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._from_row(row) if row else None

    def list_players(self):
        return [self._from_row(row) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def player_count(self):
        return self.db.count_players()
