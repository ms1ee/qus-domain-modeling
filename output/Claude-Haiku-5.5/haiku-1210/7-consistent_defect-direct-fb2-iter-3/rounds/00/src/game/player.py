"""Player profiles and their management."""
import time

MAX_PROFILES = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = int(player_id)
        self.name = name

    def __repr__(self):
        return "Player(%r, %r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, lists and deletes player profiles.

    At most MAX_PROFILES profiles are stored. Creating a new profile is always
    possible: when the store is full, the oldest profile is evicted to make room.
    """

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PROFILES:
            oldest = self.db.oldest_player_id()
            if oldest is not None:
                self.db.delete_player(oldest)
        player_id = self.db.insert_player(name, time.time())
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(int(player_id))

    def get_player(self, player_id):
        row = self.db.get_player_row(int(player_id))
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_player_rows()]
