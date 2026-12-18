"""Player model and player management."""
import time
import uuid

MAX_NAME_LENGTH = 20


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


def _to_player(row):
    if row is None:
        return None
    return Player(row["player_id"], row["name"], row["created_at"])


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        player_id = uuid.uuid4().hex[:8]
        created_at = time.time()
        if not self.db.add_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def get_player(self, player_id):
        return _to_player(self.db.get_player(player_id))

    def list_players(self):
        return [_to_player(r) for r in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
