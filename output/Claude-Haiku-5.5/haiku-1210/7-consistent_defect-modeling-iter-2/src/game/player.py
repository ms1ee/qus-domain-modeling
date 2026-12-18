"""Player profiles and profile management."""
from dataclasses import dataclass


@dataclass
class Player:
    player_id: int
    name: str


class PlayerManager:
    """Creates, lists, and deletes player profiles through the database layer."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a profile; returns None when the name is empty or already taken."""
        name = (name or "").strip()
        pid = self.db_manager.create_player(name)
        if pid is None:
            return None
        return Player(pid, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["id"], row["name"])

    def list_players(self):
        return [Player(r["id"], r["name"]) for r in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def count_players(self):
        return len(self.db_manager.list_players())
