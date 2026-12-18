"""Player profiles and profile management."""

import time

MAX_NAME_LENGTH = 20
DEFAULT_MAX_PROFILES = 10


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __str__(self):
        return self.name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager, max_profiles=DEFAULT_MAX_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if rejected."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        count = self.db.count_players()
        if count >= self.max_profiles:
            return None
        if self.db.player_name_exists(name):
            return None
        number = count + 1
        player_id = f"P{number:03d}"
        while self.db.get_player(player_id) is not None:
            number += 1
            player_id = f"P{number:03d}"
        created_at = time.time()
        self.db.save_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]
