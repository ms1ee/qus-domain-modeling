"""Player profile model and player profile management."""

import time

from utils.config import ConfigManager

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and looks up player profiles.

    Player IDs are unique and generated automatically, so display names
    do not need to be unique.
    """

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns the Player, or None if the name is invalid
        or the configured profile limit has been reached."""
        if not isinstance(name, str):
            return None
        clean = name.strip()
        if not clean or len(clean) > MAX_NAME_LENGTH:
            return None
        limit = ConfigManager().get_max_player_profiles()
        if self.db_manager.count_players() >= limit:
            return None
        player_id = self._next_player_id()
        self.db_manager.insert_player(player_id, clean, time.time())
        return Player(player_id, clean)

    def _next_player_id(self):
        existing = {row["player_id"] for row in self.db_manager.list_players()}
        index = len(existing) + 1
        while True:
            candidate = f"P{index:03d}"
            if candidate not in existing:
                return candidate
            index += 1

    def delete_player(self, player_id):
        """Delete a player. Refused while the player has unfinished battles."""
        if not player_id:
            return False
        if self.db_manager.count_unfinished_games_for_player(player_id) > 0:
            return False
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]
