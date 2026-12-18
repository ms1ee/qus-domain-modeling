"""Player entity and player management."""
import time
import uuid

MAX_PLAYER_PROFILES = 100


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, looks up and deletes players stored in the database.

    Each player is identified by a generated unique player ID. The number of
    player profiles is capped at MAX_PLAYER_PROFILES.
    """

    def __init__(self, db_manager):
        self.db = db_manager

    def _generate_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:8].upper()
            if self.db.get_player(candidate) is None:
                return candidate

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name:
            return None
        if len(self.db.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self._generate_id()
        created_at = time.time()
        self.db.add_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"])
                for r in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
