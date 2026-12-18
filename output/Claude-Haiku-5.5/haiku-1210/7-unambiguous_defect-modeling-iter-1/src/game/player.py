"""Player profiles and their management."""
import time
import uuid

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, looks up, lists and deletes player profiles."""

    def __init__(self, db_manager, max_profiles=20):
        self.db_manager = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a profile. Returns None for invalid names or when full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.max_profiles:
            return None
        player_id = self._generate_id()
        self.db_manager.insert_player(player_id, name, time.time())
        return Player(player_id, name)

    def _generate_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if self.db_manager.get_player(candidate) is None:
                return candidate

    def get_player(self, player_id):
        if not player_id:
            return None
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
