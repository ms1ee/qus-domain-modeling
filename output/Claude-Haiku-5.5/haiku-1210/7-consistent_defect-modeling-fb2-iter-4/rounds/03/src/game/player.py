"""Player profiles and player management."""
from __future__ import annotations

import time

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


class Player:
    """A player profile."""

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
    """Creates, queries and deletes player profiles (up to MAX_PLAYER_PROFILES stored)."""

    ID_PREFIX = "P"

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        clean = name.strip()
        if not clean or len(clean) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        if self.find_by_name(clean) is not None:
            return None
        number = self.db.count_players() + 1
        while True:
            player_id = f"{self.ID_PREFIX}{number:04d}"
            if self.db.get_player(player_id) is None:
                break
            number += 1
        if not self.db.create_player(player_id, clean, time.time()):
            return None
        return Player(player_id, clean)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def find_by_name(self, name):
        for player in self.list_players():
            if player.name == name:
                return player
        return None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def player_count(self):
        return self.db.count_players()
