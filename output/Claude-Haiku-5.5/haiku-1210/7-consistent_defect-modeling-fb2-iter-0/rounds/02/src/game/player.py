"""Player profiles and management.

At most MAX_PLAYER_PROFILES profiles may be stored. Once the limit is reached,
further creation attempts return None.
"""

import time
import uuid

MAX_NAME_LENGTH = 16
MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= MAX_PLAYER_PROFILES:
            return None
        if self.db_manager.get_player_row_by_name(cleaned) is not None:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db_manager.create_player(player_id, cleaned, time.time())
        return Player(player_id, cleaned)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player_row(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def get_player_by_name(self, name):
        row = self.db_manager.get_player_row_by_name(name.strip())
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db_manager.list_player_rows()]

    def list_recent_profiles(self, limit=10):
        players = self.list_players()
        return players[-limit:] if limit and limit > 0 else players
