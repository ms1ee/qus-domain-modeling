"""Player profiles and management."""

import time
import uuid

MAX_STORED_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = player_id
        self.name = name
        self.level = level
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database.

    At most MAX_STORED_PROFILES profiles are stored at once. When the store is
    full, create_player returns None; deleting a profile frees a slot.
    """

    MAX_NAME_LENGTH = 20
    MAX_PROFILES = MAX_STORED_PROFILES

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a new player profile.

        Returns Player, or None if the name is invalid or the profile store
        already holds MAX_PROFILES profiles.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if len(self.db.get_players()) >= self.MAX_PROFILES:
            return None
        player_id = self._generate_player_id()
        created_at = time.time()
        self.db.create_player(player_id, name, 1, created_at)
        return Player(player_id, name, 1, created_at)

    def _generate_player_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if self.db.get_player(candidate) is None:
                return candidate

    @staticmethod
    def _row_to_player(row):
        return Player(row["player_id"], row["name"], row["level"], row["created_at"])

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._row_to_player(row) if row else None

    def list_players(self):
        return [self._row_to_player(row) for row in self.db.get_players()]

    def get_recent_profiles(self, limit):
        """Most recently created profiles, up to `limit` entries."""
        players = self.list_players()
        players.sort(key=lambda p: p.created_at, reverse=True)
        return players[:limit]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
