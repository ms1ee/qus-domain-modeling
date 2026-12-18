"""Player profile model and management."""

import time

DEFAULT_MAX_PLAYER_PROFILES = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player({self.player_id!r}, {self.name!r})"

    def __str__(self):
        return f"{self.name}({self.player_id})"


class PlayerManager:
    """Creates, looks up and deletes player profiles."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def max_profiles(self):
        value = getattr(self.config, "max_player_profiles", None) if self.config else None
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
        return DEFAULT_MAX_PLAYER_PROFILES

    def _next_player_id(self):
        number = self.db.count_players() + 1
        while True:
            candidate = f"P{number:03d}"
            if self.db.get_player(candidate) is None:
                return candidate
            number += 1

    def create_player(self, name):
        name = (name or "").strip()
        if not name:
            return None
        if self.db.count_players() >= self.max_profiles():
            return None
        player_id = self._next_player_id()
        created_at = time.time()
        if not self.db.create_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def get_player(self, player_id):
        if not player_id:
            return None
        row = self.db.get_player(str(player_id).strip().upper())
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]

    def delete_player(self, player_id):
        if not player_id:
            return False
        return self.db.delete_player(str(player_id).strip().upper())
