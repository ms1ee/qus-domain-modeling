"""Player model and player management."""
import time

MAX_PLAYERS = 20
MAX_NAME_LENGTH = 32


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and queries player profiles."""

    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    @staticmethod
    def validate_name(name):
        """A name is valid if, after trimming surrounding whitespace, it is non-empty
        and no longer than MAX_NAME_LENGTH characters. Inner spaces are allowed."""
        if not isinstance(name, str):
            return False
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return False
        return True

    def create_player(self, name):
        if not self.validate_name(name):
            return None
        name = name.strip()
        if len(self.db.list_players()) >= self.max_players:
            return None
        player_id = self.db.add_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
