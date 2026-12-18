"""Player profiles and player management."""

import time

MAX_NAME_LENGTH = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, lists and deletes player profiles.

    The lobby quick-select list shows at most QUICK_SELECT_LIMIT profiles per page;
    creating new player IDs is never blocked by a profile count limit.
    """

    QUICK_SELECT_LIMIT = 10

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if the name is invalid or taken."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH or not name.isprintable():
            return None
        player_id = self.db_manager.insert_player(name, time.time())
        if player_id is None:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.get_players()]

    def get_player(self, player_id):
        row = self.db_manager.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
