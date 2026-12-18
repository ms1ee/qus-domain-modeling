"""Player model and player management."""
import time
import uuid
from dataclasses import dataclass


@dataclass
class Player:
    player_id: str
    name: str


class PlayerManager:
    """Creates, lists, looks up and deletes player profiles through the database.

    Each profile is identified by a generated unique player_id; display names may repeat.
    """

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if name is None:
            return None
        name = str(name).strip()
        if not name:
            return None
        player_id = uuid.uuid4().hex[:8]
        while self.db.get_player(player_id) is not None:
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
