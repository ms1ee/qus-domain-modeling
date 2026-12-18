"""Player profiles and player management."""
import time
import uuid

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = player_id
        self.name = name
        self.level = level
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r}, level={self.level})"


class PlayerManager:
    """Creates, lists and deletes player profiles.

    Every call to create_player always produces a new player ID. The lobby uses
    the configured max_player_profiles (default 10) as the quick-select list of
    most recent profiles; all profiles remain stored and reachable by ID.
    """

    def __init__(self, db_manager):
        self.db = db_manager

    def _generate_id(self):
        existing = {row["player_id"] for row in self.db.get_players()}
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if candidate not in existing:
                return candidate

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        player_id = self._generate_id()
        created_at = time.time()
        self.db.insert_player(player_id, name, 1, created_at)
        return Player(player_id, name, 1, created_at)

    def list_players(self):
        return [self._to_player(row) for row in self.db.get_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._to_player(row) if row else None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def refresh_level(self, player_id):
        """Recalculate the player's level from wins: level = 1 + wins // 3 (max 10)."""
        wins = self.db.count_wins(player_id)
        level = min(10, 1 + wins // 3)
        self.db.update_player_level(player_id, level)
        return level

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], row["level"], row["created_at"])
