"""Player model and player management."""

import time
import uuid
from dataclasses import dataclass, field


MAX_NAME_LENGTH = 20


@dataclass
class Player:
    player_id: str
    name: str
    created_at: float = field(default=0.0)


class PlayerManager:
    """Creates, queries and deletes players through the database layer."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], float(row["created_at"]))

    def create_player(self, name):
        """Create a player. Returns Player, or None when name is empty, too long or duplicated."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.get_player_by_name(cleaned) is not None:
            return None
        player = Player(uuid.uuid4().hex[:8], cleaned, time.time())
        if not self.db_manager.insert_player(player.player_id, player.name, player.created_at):
            return None
        return player

    def get_player(self, player_id):
        row = self.db_manager.get_player(str(player_id))
        return self._to_player(row) if row else None

    def list_players(self):
        return [self._to_player(row) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(str(player_id))
