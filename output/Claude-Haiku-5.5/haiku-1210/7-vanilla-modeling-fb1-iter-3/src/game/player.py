"""Player profiles and player management."""

import time
import uuid

from utils.config import MAX_PLAYER_PROFILES

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, lists and deletes player profiles (max 10 by default)."""

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db_manager = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.max_profiles:
            return None
        if self.db_manager.player_name_exists(cleaned):
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        self.db_manager.insert_player(player_id, cleaned, created_at)
        return Player(player_id, cleaned, created_at)

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["created_at"])
                for row in self.db_manager.list_players()]

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def delete_player(self, player_id):
        """Delete a profile; refused while the player has an unfinished battle."""
        if self.db_manager.has_unfinished_games_for(player_id):
            return False
        return self.db_manager.delete_player(player_id)
