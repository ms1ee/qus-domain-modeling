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


class PlayerManager:
    """Creates, lists, looks up and deletes players."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.player_name_exists(name):
            return None
        player_id = uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        if not self.db.insert_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db.remove_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"])
                for r in self.db.fetch_players()]
