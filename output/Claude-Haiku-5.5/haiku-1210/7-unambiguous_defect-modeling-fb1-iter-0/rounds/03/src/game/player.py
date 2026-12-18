"""Player model and profile management."""
import time

MAX_PLAYER_NAME_LENGTH = 20
DEFAULT_MAX_PLAYER_PROFILES = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def _max_profiles(self):
        if self.config is not None:
            return self.config.get_max_player_profiles()
        return DEFAULT_MAX_PLAYER_PROFILES

    def _next_player_id(self):
        number = self.db.count_players() + 1
        while True:
            candidate = f"P{number:03d}"
            if self.db.get_player(candidate) is None:
                return candidate
            number += 1

    def create_player(self, name):
        """Create a player profile. Returns Player, or None when validation fails.

        Player IDs are the unique identifiers; display names may repeat.
        """
        cleaned = (name or "").strip()
        if not cleaned or len(cleaned) > MAX_PLAYER_NAME_LENGTH:
            return None
        if self.db.count_players() >= self._max_profiles():
            return None
        player_id = self._next_player_id()
        created_at = time.time()
        self.db.add_player(player_id, cleaned, created_at)
        return Player(player_id, cleaned, created_at)

    def _from_row(self, row):
        return Player(row["player_id"], row["name"], row["created_at"])

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._from_row(row) if row else None

    def list_players(self):
        return [self._from_row(row) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
