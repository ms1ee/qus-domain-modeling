"""Player model and player profile management."""
import time
import uuid
from dataclasses import dataclass
from typing import Optional

DEFAULT_MAX_PLAYER_PROFILES = 20
MAX_NAME_LENGTH = 12


@dataclass
class Player:
    player_id: str
    name: str
    created_at: Optional[float] = None


class PlayerManager:
    """Creates, deletes and lists player profiles stored in the database."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def _max_profiles(self):
        if self.config is None:
            return DEFAULT_MAX_PLAYER_PROFILES
        return self.config.get_max_player_profiles()

    def create_player(self, name):
        """Create a player profile. Returns the Player, or None if the request is invalid."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.find_player_by_name(name) is not None:
            return None
        if self.db.count_players() >= self._max_profiles():
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        if not self.db.insert_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        """Delete a player. Players with unfinished battles cannot be deleted."""
        if self.db.has_unfinished_game(player_id):
            return False
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["created_at"])
                for row in self.db.list_players()]
