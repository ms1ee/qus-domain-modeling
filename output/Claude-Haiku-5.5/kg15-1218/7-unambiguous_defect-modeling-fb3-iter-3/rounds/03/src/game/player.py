"""Player profiles and profile management."""

import time
from dataclasses import dataclass

DEFAULT_MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 20


@dataclass
class Player:
    player_id: str
    name: str
    created_at: float = 0.0


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, max_profiles=DEFAULT_MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a player profile. Returns the Player, or None if the input is rejected."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        if self.db.player_name_exists(name):
            return None
        player_id = self._next_player_id()
        created_at = time.time()
        self.db.create_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def _next_player_id(self):
        existing = {row["player_id"] for row in self.db.list_players()}
        number = 1
        while f"P{number:03d}" in existing:
            number += 1
        return f"P{number:03d}"

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]
