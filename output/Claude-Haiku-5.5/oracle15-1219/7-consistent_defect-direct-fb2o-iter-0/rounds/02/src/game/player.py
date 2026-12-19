"""Player profiles and profile management."""

from __future__ import annotations

import sqlite3
import time


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Manages stored player profiles (at most MAX_PROFILES stored at a time)."""

    MAX_PROFILES = 10

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a profile. Returns None for empty/duplicate names or when the cap is reached."""
        name = (name or "").strip()
        if not name:
            return None
        if self.db.count_players() >= self.MAX_PROFILES:
            return None
        try:
            player_id = self.db.insert_player(name, int(time.time()))
        except sqlite3.IntegrityError:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.get_players()]
