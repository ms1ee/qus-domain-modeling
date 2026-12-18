import sqlite3
import time
import uuid

MAX_PLAYERS = 20
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and queries player profiles."""

    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_players:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        now = time.time()
        for _ in range(10):
            player_id = "P" + uuid.uuid4().hex[:6].upper()
            try:
                self.db.add_player(player_id, name, now)
            except sqlite3.IntegrityError:
                if self.db.get_player_by_name(name) is not None:
                    return None
                continue
            return Player(player_id, name, now)
        return None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]
