"""Player profiles and their management."""
import sqlite3
import time
import uuid

MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = str(player_id)
        self.name = name
        self.level = int(level)
        self.created_at = created_at if created_at is not None else time.time()

    def __str__(self):
        return f"{self.name}({self.player_id})"

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, reads and deletes player profiles through the database layer."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        cleaned = (name or "").strip()
        if not cleaned:
            return None
        if len(self.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        try:
            self.db.insert_player(player_id, cleaned, 1, created_at)
        except sqlite3.Error:
            return None
        return Player(player_id, cleaned, 1, created_at)

    def get_player(self, player_id):
        row = self.db.get_player_row(str(player_id))
        if row is None:
            return None
        return self._to_player(row)

    def list_players(self):
        return [self._to_player(row) for row in self.db.list_player_rows()]

    def delete_player(self, player_id):
        return self.db.delete_player(str(player_id))

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], row["level"], row["created_at"])
