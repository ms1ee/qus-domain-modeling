"""Player profiles and management (max 10 profiles)."""

import time
import uuid

MAX_NAME_LENGTH = 20
DEFAULT_MAX_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager, max_profiles=DEFAULT_MAX_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def _generate_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if self.db.get_player(candidate) is None:
                return candidate

    def create_player(self, name):
        """Create a player profile. Returns None when the name is invalid, duplicated or the limit is reached."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        player_id = self._generate_id()
        if not self.db.add_player(player_id, cleaned, time.time()):
            return None
        return Player(player_id, cleaned)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
