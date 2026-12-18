"""Player profiles and player management."""
from dataclasses import dataclass

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


@dataclass
class Player:
    player_id: int
    name: str


class PlayerManager:
    """Creates, queries and deletes player profiles stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player.

        Returns a Player, or None when the name is empty/overlong/duplicate or
        when the system already stores MAX_PLAYER_PROFILES profiles. Deleting a
        profile frees a slot; new player IDs are never reused.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= MAX_PLAYER_PROFILES:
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
