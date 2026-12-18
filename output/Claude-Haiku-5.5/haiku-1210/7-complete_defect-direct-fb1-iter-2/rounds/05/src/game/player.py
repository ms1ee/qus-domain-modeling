"""Player model and management."""
import time


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, queries and deletes player records through the database layer."""

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    @staticmethod
    def _wrap(row):
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = self.db.insert_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        return self._wrap(self.db.get_player(player_id))

    def get_player_by_name(self, name):
        return self._wrap(self.db.get_player_by_name(name))

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
