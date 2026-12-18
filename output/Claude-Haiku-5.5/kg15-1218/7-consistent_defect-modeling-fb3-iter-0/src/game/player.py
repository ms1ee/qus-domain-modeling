"""Player profile model and management."""

import time

MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = str(player_id)
        self.name = str(name)
        self.level = int(level)
        self.created_at = created_at if created_at is not None else time.time()

    def __str__(self):
        return f"{self.name}({self.player_id})"

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database."""

    ID_PREFIX = "P"
    MAX_NAME_LENGTH = 20
    MAX_PROFILES = MAX_PLAYER_PROFILES

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if the name is invalid, taken,
        or the maximum of 10 stored profiles has already been reached."""
        if name is None:
            return None
        clean_name = str(name).strip()
        if not clean_name or len(clean_name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.MAX_PROFILES:
            return None
        if self.db.find_player_by_name(clean_name) is not None:
            return None
        player_id = self._next_player_id()
        created = time.time()
        self.db.insert_player(player_id, clean_name, 1, created)
        return Player(player_id, clean_name, 1, created)

    def _next_player_id(self):
        number = self.db.count_players() + 1
        while self.db.get_player(f"{self.ID_PREFIX}{number:03d}") is not None:
            number += 1
        return f"{self.ID_PREFIX}{number:03d}"

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], row.get("level", 1), row.get("created_at"))

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._to_player(row) if row else None

    def list_players(self):
        return [self._to_player(row) for row in self.db.list_players()]

    def find_player(self, identifier):
        text = str(identifier).strip()
        if not text:
            return None
        row = self.db.get_player(text)
        if row is None:
            row = self.db.find_player_by_name(text)
        return self._to_player(row) if row else None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
