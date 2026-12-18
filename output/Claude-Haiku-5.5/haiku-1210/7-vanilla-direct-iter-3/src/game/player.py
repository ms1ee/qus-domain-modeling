"""Player profile model and management."""

import time

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles (max 10)."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        cleaned = (name or "").strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db_manager.add_player(cleaned, int(time.time()))
        if player_id is None:
            return None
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
