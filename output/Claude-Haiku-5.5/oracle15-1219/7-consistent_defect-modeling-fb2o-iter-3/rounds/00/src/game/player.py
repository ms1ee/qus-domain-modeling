"""Player profiles and player profile management."""

import time
import uuid
from dataclasses import dataclass
from typing import Optional

MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 20


@dataclass
class Player:
    player_id: str
    name: str
    created_at: Optional[float] = None


class PlayerManager:
    """Creates, lists and deletes player profiles.

    At most `max_profiles` profiles are stored. Creating a new profile when the
    store is full always succeeds: the oldest stored profile is removed first.
    """

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"])
                for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        profiles = self.db.list_players()  # ordered by creation time
        if any(row["name"] == name for row in profiles):
            return None
        while profiles and len(profiles) >= self.max_profiles:
            oldest = profiles.pop(0)
            self.db.delete_player(oldest["player_id"])
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        if not self.db.save_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
