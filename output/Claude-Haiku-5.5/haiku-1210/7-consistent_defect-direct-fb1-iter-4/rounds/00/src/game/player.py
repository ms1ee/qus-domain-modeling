"""Player profiles and player management."""
from dataclasses import dataclass

MAX_NAME_LENGTH = 20


@dataclass
class Player:
    player_id: int
    name: str


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None for empty/overlong/duplicate names."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        player_id = self.db_manager.insert_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
