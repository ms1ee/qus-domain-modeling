"""Player model and player management."""

import time
from dataclasses import dataclass
from typing import List, Optional

from data.database import DatabaseManager

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


@dataclass
class Player:
    """A registered player."""

    player_id: int
    name: str


class PlayerManager:
    """Creates, queries and deletes player records."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    def create_player(self, name: str) -> Optional[Player]:
        """Create a player; returns None for empty, too long, duplicate names,
        or when the maximum number of player profiles has been reached."""
        if name is None:
            return None
        clean = name.strip()
        if not clean or len(clean) > MAX_NAME_LENGTH:
            return None
        if len(self.db.get_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self.db.insert_player(clean, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id=player_id, name=clean)

    def delete_player(self, player_id: int) -> bool:
        return self.db.delete_player(player_id)

    def get_player(self, player_id: int) -> Optional[Player]:
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(player_id=row["player_id"], name=row["name"])

    def list_players(self) -> List[Player]:
        return [Player(player_id=row["player_id"], name=row["name"])
                for row in self.db.get_players()]
