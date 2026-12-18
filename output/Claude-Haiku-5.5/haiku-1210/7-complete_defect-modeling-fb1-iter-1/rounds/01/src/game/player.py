"""Player model and player ID management."""
import time
import uuid

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return "Player(%r, %r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, lists and deletes players stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player; returns None if the name is empty, too long or already used."""
        if name is None:
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.get_player_by_name(name) is not None:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        self.db_manager.add_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["created_at"])
                for row in self.db_manager.list_players()]
