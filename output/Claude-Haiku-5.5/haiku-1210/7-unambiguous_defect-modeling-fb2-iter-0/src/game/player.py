"""Player profiles and profile management."""

import time

MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 16


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = str(player_id)
        self.name = str(name)
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return f"{self.name}({self.player_id})"


class PlayerManager:
    """Creates, lists, looks up and deletes player profiles through the DataStore."""

    MAX_PROFILES = MAX_PLAYER_PROFILES
    MAX_NAME_LENGTH = MAX_NAME_LENGTH

    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.max_player_profiles = MAX_PLAYER_PROFILES

    def is_full(self):
        return self.db_manager.count_players() >= self.max_player_profiles

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.is_full():
            return None
        existing = {row["player_id"] for row in self.db_manager.list_players()}
        number = 1
        while f"P{number:03d}" in existing:
            number += 1
        player_id = f"P{number:03d}"
        created_at = time.time()
        self.db_manager.create_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db_manager.list_players()]
