"""Player profiles and player management."""
import re
import sqlite3
import time

MAX_PLAYERS = 100
MAX_NAME_LENGTH = 16
NAME_PATTERN = re.compile(r"^[\w\u4e00-\u9fff][\w\u4e00-\u9fff ]{0,%d}$" % (MAX_NAME_LENGTH - 1))


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid, duplicated or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not NAME_PATTERN.match(name):
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        try:
            player_id = self.db.insert_player(name, int(time.time()))
        except sqlite3.IntegrityError:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        """Delete a player. Refused while the player has unfinished battles."""
        if self.db.get_player(player_id) is None:
            return False
        if self.db.has_ongoing_games(player_id):
            return False
        return self.db.delete_player_row(player_id)
