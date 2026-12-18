"""Player model and player management (up to 10 profiles)."""

import time
import uuid

from utils.config import MAX_PLAYERS

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = player_id
        self.name = name
        self.level = level
        self.created_at = created_at if created_at is not None else time.time()

    @classmethod
    def from_record(cls, record):
        return cls(record["player_id"], record["name"], record["level"], record["created_at"])

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return f"{self.name}({self.player_id})"


class PlayerManager:
    MAX_PLAYERS = MAX_PLAYERS

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player profile. Returns the Player, or None if it cannot be created.

        Names may repeat; only the player count limit and name validity are enforced.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.MAX_PLAYERS:
            return None
        player_id = self._generate_player_id()
        created_at = time.time()
        self.db_manager.add_player(player_id, name, 1, created_at)
        return Player(player_id, name, 1, created_at)

    def _generate_player_id(self):
        while True:
            player_id = "P" + uuid.uuid4().hex[:6].upper()
            if self.db_manager.get_player(player_id) is None:
                return player_id

    def delete_player(self, player_id):
        return self.db_manager.remove_player(player_id)

    def get_player(self, player_id):
        record = self.db_manager.get_player(player_id)
        return Player.from_record(record) if record else None

    def list_players(self):
        return [Player.from_record(record) for record in self.db_manager.get_players()]
