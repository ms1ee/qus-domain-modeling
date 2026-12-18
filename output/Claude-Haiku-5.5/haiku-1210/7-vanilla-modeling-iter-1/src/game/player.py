"""Player profiles management."""
import time

MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name, created_at=None, level=1):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at
        self.level = level

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles (at most 10)."""

    def __init__(self, db_manager, max_players=MAX_PLAYER_PROFILES):
        self.db_manager = db_manager
        self.max_players = max_players

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], row["created_at"], row["level"])

    def create_player(self, name):
        """Create a player. Returns the Player, or None if invalid, duplicate or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.max_players:
            return None
        created_at = time.time()
        player_id = self.db_manager.create_player(name, created_at)
        if player_id is None:
            return None
        return Player(player_id, name, created_at, 1)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def list_players(self):
        return [self._to_player(row) for row in self.db_manager.get_players()]

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        return self._to_player(row) if row else None

    def get_player_by_name(self, name):
        row = self.db_manager.get_player_by_name(name)
        return self._to_player(row) if row else None
