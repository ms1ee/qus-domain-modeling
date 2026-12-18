"""Player profiles and their management."""
import time
import uuid


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and lists player profiles stored in the database."""

    MAX_PLAYER_PROFILES = 100
    MAX_NAME_LENGTH = 64

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Return the new Player, or None when the profile limit is reached.

        Non-string or blank names are converted to a usable default name instead of being rejected.
        """
        if name is None:
            name = ""
        text = str(name).strip()
        if not text:
            text = f"Player{uuid.uuid4().hex[:4].upper()}"
        if len(text) > self.MAX_NAME_LENGTH:
            text = text[:self.MAX_NAME_LENGTH]
        if len(self.list_players()) >= self.MAX_PLAYER_PROFILES:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db.add_player(player_id, text, time.time())
        return Player(player_id, text)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.get_players()]
