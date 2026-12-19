"""Player model and player-ID management."""
import time
from dataclasses import dataclass

MAX_PLAYER_PROFILES = 10


@dataclass
class Player:
    player_id: str
    name: str
    created_at: int = 0


class PlayerManager:
    MAX_NAME_LENGTH = 20
    MAX_PLAYERS = MAX_PLAYER_PROFILES

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player with an auto-generated ID.

        Returns None on invalid/duplicate name, or when the maximum number of
        player profiles has already been reached.
        """
        if self.db.count_players() >= self.MAX_PLAYERS:
            return None
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        index = self.db.count_players() + 1
        player_id = f"P{index:03d}"
        while self.db.get_player(player_id) is not None:
            index += 1
            player_id = f"P{index:03d}"
        created_at = int(time.time())
        if not self.db.add_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]
