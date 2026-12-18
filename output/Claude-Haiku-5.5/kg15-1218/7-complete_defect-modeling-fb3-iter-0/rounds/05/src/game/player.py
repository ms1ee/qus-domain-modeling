"""Player model and player management."""

import time
import uuid
from dataclasses import dataclass, field


MAX_PLAYER_PROFILES = 10


@dataclass
class Player:
    player_id: str
    name: str
    created_at: float = field(default=0.0)


class PlayerManager:
    """Creates, queries and deletes player profiles through the database layer.

    Player identity is the generated player_id; names may repeat.
    At most MAX_PLAYER_PROFILES profiles may exist at the same time.
    """

    def __init__(self, db_manager):
        self.db_manager = db_manager

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], float(row["created_at"]))

    def create_player(self, name):
        """Create a player profile. Returns Player, or None when the name is empty,
        the maximum number of profiles has been reached, or storage fails."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned:
            return None
        if len(self.db_manager.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player = Player(uuid.uuid4().hex[:12], cleaned, time.time())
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
