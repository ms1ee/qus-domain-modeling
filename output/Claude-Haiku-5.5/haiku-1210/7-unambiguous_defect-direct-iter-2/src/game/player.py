"""Player profiles and their management."""
from __future__ import annotations

import time
from typing import List, Optional

MAX_PLAYERS = 20
MAX_NAME_LENGTH = 12


class Player:
    """A player profile."""

    def __init__(self, player_id: int, name: str) -> None:
        self.player_id = player_id
        self.name = name

    def __repr__(self) -> str:
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other) -> bool:
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self) -> int:
        return hash(self.player_id)


class PlayerManager:
    """Creates, deletes and lists player profiles stored in the database."""

    def __init__(self, db_manager) -> None:
        self.db = db_manager

    def create_player(self, name: str) -> Optional[Player]:
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db.add_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id: int) -> bool:
        return self.db.delete_player(player_id)

    def get_player(self, player_id: int) -> Optional[Player]:
        if player_id is None:
            return None
        row = self.db.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self) -> List[Player]:
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]
