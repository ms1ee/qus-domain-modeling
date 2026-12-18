"""Player profile model and management (max 10 profiles by default)."""
import time

from data.database import DatabaseManager  # noqa: F401  (documented dependency)


class Player:
    def __init__(self, player_id, name, level=1):
        self.player_id = str(player_id)
        self.name = name
        self.level = int(level)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    DEFAULT_MAX_PLAYERS = 10
    MAX_NAME_LENGTH = 12

    def __init__(self, db_manager, max_players=DEFAULT_MAX_PLAYERS):
        self.db = db_manager
        self.max_players = int(max_players)

    def create_player(self, name):
        """Create a player profile. Returns the Player, or None if not allowed."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        count = self.db.count_players()
        if count >= self.max_players:
            return None
        if self.db.player_name_exists(name):
            return None
        index = count + 1
        while self.db.player_id_exists(f"P{index:03d}"):
            index += 1
        player_id = f"P{index:03d}"
        self.db.create_player(player_id, name, 1, time.time())
        return Player(player_id, name, 1)

    def delete_player(self, player_id):
        return self.db.delete_player(str(player_id))

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["level"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(str(player_id))
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["level"])
