"""Player profiles and player ID management."""

import time

from data.database import DatabaseManager  # noqa: F401  (documented dependency)


class Player:
    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = player_id
        self.name = name
        self.level = level
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


def _to_player(row):
    return Player(row["player_id"], row["name"], row["level"], row["created_at"])


class PlayerManager:
    """Creates, looks up and deletes player profiles.

    Player IDs are generated automatically (P0001, P0002, ...). The configured profile
    slot count (max_player_profiles) is shown as a guide; new player IDs can always be
    created regardless of how many profiles already exist.
    """

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db_manager.get_player_by_name(name) is not None:
            return None
        player_id = self._generate_player_id()
        created_at = time.time()
        if not self.db_manager.insert_player(player_id, name, created_at, 1):
            return None
        return Player(player_id, name, 1, created_at)

    def _generate_player_id(self):
        number = self.db_manager.count_players() + 1
        while True:
            candidate = f"P{number:04d}"
            if self.db_manager.get_player(candidate) is None:
                return candidate
            number += 1

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        return _to_player(row) if row else None

    def find_player(self, key):
        key = (key or "").strip()
        if not key:
            return None
        player = self.get_player(key)
        if player is None:
            row = self.db_manager.get_player_by_name(key)
            player = _to_player(row) if row else None
        return player

    def list_players(self):
        return [_to_player(row) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
