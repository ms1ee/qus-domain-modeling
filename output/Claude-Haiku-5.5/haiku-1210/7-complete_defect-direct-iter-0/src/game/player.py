"""Player model and player management."""

import time

MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes players through the database layer."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Return the new Player, or None if the name is empty, too long or taken."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        player_id = self.db_manager.create_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["id"], row["name"])

    def list_players(self):
        return [Player(r["id"], r["name"]) for r in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
