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
    """Creates, lists, looks up and deletes players through the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if name is None:
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = uuid.uuid4().hex[:8]
        if not self.db.insert_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return None if row is None else Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]
