"""Player profiles and profile management."""

import time


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes player profiles.

    At most MAX_PROFILES profiles are stored. Creating a new player always
    succeeds: when the store is full, the oldest profile is evicted to make room.
    Battle records keep the evicted player's ID.
    """

    MAX_PROFILES = 10
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        cleaned = name.strip() if isinstance(name, str) else ""
        if not cleaned or len(cleaned) > self.MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.MAX_PROFILES:
            oldest = self.db_manager.oldest_player_id()
            if oldest is not None:
                self.db_manager.delete_player(oldest)
        player_id = self.db_manager.insert_player(cleaned, time.time())
        return Player(player_id, cleaned)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
