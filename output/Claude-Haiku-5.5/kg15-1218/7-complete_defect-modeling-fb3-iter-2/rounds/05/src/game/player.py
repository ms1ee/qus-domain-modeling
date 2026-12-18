"""Player model and player management."""

import time
import uuid
from dataclasses import dataclass

from data.database import DatabaseManager

MAX_NAME_LENGTH = None  # no length limit on display names
MAX_PLAYERS = 10


@dataclass
class Player:
    player_id: str
    name: str


class PlayerManager:
    """Creates, lists and deletes players using the database."""

    def __init__(self, db_manager):
        if isinstance(db_manager, str):
            db_manager = DatabaseManager(db_manager)
        self.db = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name:
            return None
        if MAX_NAME_LENGTH is not None and len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= MAX_PLAYERS:
            return None
        if self.db.find_player_by_name(name):
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        if not self.db.add_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
