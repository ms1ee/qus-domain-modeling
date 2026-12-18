"""Player profile model and management."""
import time

MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 20


class Player:
    """A registered player profile."""

    def __init__(self, player_id, name):
        self.player_id = str(player_id)
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        player_id = self.db.add_player(name, time.time())
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["id"], row["name"])
