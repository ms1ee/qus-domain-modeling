"""Player profiles and profile management."""

import time
import uuid
from datetime import datetime

from utils.config import DEFAULT_MAX_PLAYER_PROFILES

MAX_NAME_LENGTH = 16


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database.

    Profiles are identified by generated player IDs, so display names do not
    need to be unique. The number of stored profiles is capped at max_profiles.
    """

    def __init__(self, db_manager, max_profiles=DEFAULT_MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    @staticmethod
    def _to_player(row):
        created = row.get("created_at")
        created_at = datetime.fromtimestamp(created) if created is not None else None
        return Player(row["player_id"], row["name"], created_at)

    def create_player(self, name):
        """Create a profile. Returns the Player, or None if the name is invalid or the list is full."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        player_id = "P" + uuid.uuid4().hex[:6].upper()
        while self.db.get_player(player_id) is not None:
            player_id = "P" + uuid.uuid4().hex[:6].upper()
        created_at = time.time()
        self.db.create_player(player_id, cleaned, created_at)
        return Player(player_id, cleaned, datetime.fromtimestamp(created_at))

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._to_player(row) if row else None

    def list_players(self):
        return [self._to_player(row) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
