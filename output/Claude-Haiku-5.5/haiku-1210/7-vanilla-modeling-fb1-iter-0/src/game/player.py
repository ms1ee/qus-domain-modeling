"""Player profile management."""

import sqlite3
import time
import uuid
from dataclasses import dataclass

from utils.config import MAX_PLAYER_PROFILES


@dataclass
class Player:
    player_id: str
    name: str


class PlayerManager:
    """Creates, lists and deletes player profiles (limited to MAX_PLAYER_PROFILES).

    Each profile is identified by a unique player ID; display names may repeat.
    """

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a profile. Returns a Player, or None when the name is empty or the limit is reached."""
        name = (name or "").strip()
        if not name:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        try:
            self.db.create_player(player_id, name, time.time())
        except sqlite3.Error:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None
