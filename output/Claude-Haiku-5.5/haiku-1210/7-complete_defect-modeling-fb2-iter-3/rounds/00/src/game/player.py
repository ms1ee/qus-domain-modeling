"""Player model and player management."""

import time
import uuid
from dataclasses import dataclass

MAX_NAME_LENGTH = 20


@dataclass
class Player:
    player_id: str
    name: str


class PlayerManager:
    """Creates, lists and deletes players through the database layer."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Return the new Player, or None when the name is empty, duplicated or too long."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if any(row["name"] == name for row in self.db.list_players()):
            return None
        player_id = uuid.uuid4().hex[:8]
        if not self.db.add_player(player_id, name, int(time.time())):
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None
