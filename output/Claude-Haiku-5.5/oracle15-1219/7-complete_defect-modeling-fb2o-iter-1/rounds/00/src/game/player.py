"""Player model and player ID management."""

import time
import uuid


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns the Player, or None if the name is empty, too long or taken."""
        name = (name or "").strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.player_name_exists(name):
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db.create_player(player_id, name, time.time())
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None
