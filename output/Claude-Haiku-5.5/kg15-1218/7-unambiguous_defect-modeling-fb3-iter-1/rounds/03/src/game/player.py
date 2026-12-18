"""Player profile model and profile management."""
import time

DEFAULT_LEVEL = 1
MAX_PLAYER_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name, level=DEFAULT_LEVEL, created_at=None):
        self.player_id = player_id
        self.name = name
        self.level = level
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.max_profiles = MAX_PLAYER_PROFILES

    @staticmethod
    def _from_row(row):
        return Player(row["player_id"], row["name"], row["level"], row["created_at"])

    def list_players(self):
        return [self._from_row(row) for row in self.db.list_player_rows()]

    def get_player(self, player_id):
        row = self.db.get_player_row(player_id)
        return self._from_row(row) if row is not None else None

    def create_player(self, name):
        """Create a profile. Returns the Player, or None when the profile limit has been reached.

        Non-string or empty names are normalised to a generated default name instead of being
        rejected, so that every creation request yields a usable profile while capacity remains.
        """
        if self.db.count_players() >= self.max_profiles:
            return None
        if name is None:
            name = ""
        name = str(name).strip()
        taken = {row["player_id"] for row in self.db.list_player_rows()}
        number = 1
        while f"P{number:03d}" in taken:
            number += 1
        player_id = f"P{number:03d}"
        if not name:
            name = f"Player{number}"
        player = Player(player_id, name, DEFAULT_LEVEL, time.time())
        self.db.insert_player(player.player_id, player.name, player.level, player.created_at)
        return player

    def delete_player(self, player_id):
        return self.db.delete_player_row(player_id)

    def set_level(self, player_id, level):
        if not isinstance(level, int) or level < 1:
            return False
        return self.db.update_player_level(player_id, level)
