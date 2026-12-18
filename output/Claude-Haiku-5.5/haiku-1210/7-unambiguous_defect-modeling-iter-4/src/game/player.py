"""Player model and player profile management."""
import time
import uuid

DEFAULT_MAX_PLAYER_PROFILES = 20
MAX_NAME_LENGTH = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, deletes and looks up player profiles."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def max_profiles(self):
        if self.config is not None:
            return self.config.get_max_player_profiles()
        return DEFAULT_MAX_PLAYER_PROFILES

    def _new_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if self.db.get_player(candidate) is None:
                return candidate

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if the input is invalid or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles():
            return None
        if self.db.player_name_exists(name):
            return None
        player_id = self._new_id()
        self.db.create_player(player_id, name, time.time())
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]
