"""Player model and player management."""
import datetime
import sqlite3
import time
import uuid
from dataclasses import dataclass

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


@dataclass
class Player:
    player_id: str
    name: str
    created_at: datetime.datetime | None = None


class PlayerManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    @staticmethod
    def _to_player(row):
        return Player(
            player_id=row["player_id"],
            name=row["name"],
            created_at=datetime.datetime.fromtimestamp(row["created_at"]),
        )

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db_manager.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        if self.db_manager.get_player_by_name(name) is not None:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created = int(time.time())
        try:
            self.db_manager.create_player(player_id, name, created)
        except sqlite3.IntegrityError:
            return None
        return Player(player_id, name, datetime.datetime.fromtimestamp(created))

    def get_player(self, player_id):
        row = self.db_manager.get_player(str(player_id))
        return self._to_player(row) if row else None

    def get_player_by_name(self, name):
        row = self.db_manager.get_player_by_name(name)
        return self._to_player(row) if row else None

    def list_players(self):
        return [self._to_player(row) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(str(player_id))
