"""Player model and player management."""

import time
import uuid

MAX_NAME_LENGTH = 12


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, looks up, lists and deletes players through the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _new_player_id(self):
        while True:
            candidate = "P" + uuid.uuid4().hex[:6].upper()
            if self.db.get_player(candidate) is None:
                return candidate

    def create_player(self, name):
        """Return the new Player, or None when the name is empty, too long or taken."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = self._new_player_id()
        self.db.create_player(player_id, name, int(time.time()))
        return Player(player_id, name)

    def get_player(self, player_id):
        if not player_id:
            return None
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
