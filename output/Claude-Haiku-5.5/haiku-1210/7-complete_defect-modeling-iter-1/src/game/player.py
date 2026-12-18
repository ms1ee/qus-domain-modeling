"""Player model and player management."""

import time
import uuid

MAX_NAME_LENGTH = 20


class Player:
    """A player participating in battles."""

    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists, and deletes players through the database layer."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid or duplicated."""
        cleaned = (name or "").strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db.player_name_exists(cleaned):
            return None
        player_id = uuid.uuid4().hex[:8]
        created_at = int(time.time())
        self.db.insert_player(player_id, cleaned, created_at)
        return Player(player_id, cleaned, created_at)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["created_at"])
                for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])
