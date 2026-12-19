"""Player profiles and player management."""
import sqlite3
import time

MAX_NAME_LENGTH = 12
MAX_PLAYER_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = str(player_id)
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists, looks up and deletes player profiles (max 10 stored profiles)."""

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a new player with an auto-generated ID.

        Returns None if the name is invalid or duplicated, or if the number of
        stored profiles has already reached the configured maximum.
        Deleting a profile frees a slot; generated IDs remain unique.
        """
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        if len(self.db.list_players()) >= self.max_profiles:
            return None
        player_id = self.db.next_player_id()
        try:
            self.db.insert_player(player_id, name, int(time.time()))
        except sqlite3.Error:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
