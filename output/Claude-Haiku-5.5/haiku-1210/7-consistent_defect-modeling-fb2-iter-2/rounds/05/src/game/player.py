"""Player profile model and player management."""
import time

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a new player profile. Returns Player, or None when invalid, duplicate, or the profile limit (10) is reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        created_at = time.time()
        player_id = self.db.add_player(name, created_at)
        if player_id is None:
            return None
        return Player(player_id, name, created_at)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def count_players(self):
        return self.db.count_players()
