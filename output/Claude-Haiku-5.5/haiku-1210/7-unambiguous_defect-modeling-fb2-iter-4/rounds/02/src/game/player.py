"""Player model and player management."""
import time
import uuid

MAX_NAME_LENGTH = 20
DEFAULT_MAX_PLAYERS = 100


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and queries player profiles."""

    def __init__(self, db_manager, max_players=DEFAULT_MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_players:
            return None
        player_id = self._generate_id()
        if not self.db.add_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def _generate_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:8].upper()
            if self.db.get_player(candidate) is None:
                return candidate

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]
