"""Player profiles and player management."""

import time
import uuid

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name, created_at=None, level=1):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at if created_at is not None else time.time()
        self.level = level

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database.

    At most MAX_PLAYER_PROFILES profiles are stored; once the cap is reached,
    create_player returns None.
    """

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    @staticmethod
    def _from_row(row):
        return Player(row["player_id"], row["name"], row["created_at"], row["level"])

    def profile_limit_reached(self):
        return len(self.db.list_players()) >= self.max_profiles

    def create_player(self, name):
        cleaned = (name or "").strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.profile_limit_reached():
            return None
        player_id = uuid.uuid4().hex[:8]
        created_at = time.time()
        self.db.upsert_player(player_id, cleaned, created_at, 1)
        return Player(player_id, cleaned, created_at, 1)

    def list_players(self):
        return [self._from_row(row) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._from_row(row) if row is not None else None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
