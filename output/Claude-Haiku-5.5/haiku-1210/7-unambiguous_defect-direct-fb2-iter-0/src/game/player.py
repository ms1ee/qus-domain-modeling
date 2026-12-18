"""Player model and player management."""

from __future__ import annotations

import sqlite3
import time

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        if not isinstance(other, Player):
            return NotImplemented
        return self.player_id == other.player_id and self.name == other.name

    def __hash__(self):
        return hash((self.player_id, self.name))


class PlayerManager:
    """Creates, queries and deletes players through the database layer."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name) -> Player | None:
        """Create a player. Returns None when the name is invalid, duplicated,
        too long, or the player limit has been reached."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH or any(ch in cleaned for ch in "\r\n\t"):
            return None
        if self.db_manager.count_players() >= MAX_PLAYERS:
            return None
        try:
            player_id = self.db_manager.insert_player(cleaned, int(time.time()))
        except sqlite3.IntegrityError:
            return None
        return Player(player_id, cleaned)

    def delete_player(self, player_id) -> bool:
        """Delete a player. Returns False if missing or still in an ongoing game."""
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id) -> Player | None:
        """Return the player with the given id, or None."""
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self) -> list:
        """Return all players ordered by id."""
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]
