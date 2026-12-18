"""Player model and player management."""
import time
import uuid

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Creates a player; returns Player, or None if name is empty, too long or duplicated."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        if not self.db.insert_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
