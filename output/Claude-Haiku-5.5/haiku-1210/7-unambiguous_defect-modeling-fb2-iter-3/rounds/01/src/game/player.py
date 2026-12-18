"""Player model and player management."""

import time


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    MAX_PLAYERS = 20
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.MAX_PLAYERS:
            return None

        number = self.db.count_players() + 1
        player_id = f"P{number:03d}"
        while self.db.get_player_row(player_id) is not None:
            number += 1
            player_id = f"P{number:03d}"

        created = self.db.create_player(player_id, name, int(time.time()))
        if not created:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_player_rows()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
