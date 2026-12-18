"""Player profiles and their management."""

import time
import uuid

DEFAULT_MAX_PLAYER_PROFILES = 20
MAX_NAME_LENGTH = 12


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, config_manager=None):
        self.db_manager = db_manager
        self.config_manager = config_manager

    def _max_profiles(self):
        if self.config_manager is None:
            return DEFAULT_MAX_PLAYER_PROFILES
        return self.config_manager.get_max_player_profiles()

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self._max_profiles():
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        created_at = time.time()
        if not self.db_manager.add_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def list_players(self):
        return [
            Player(row["player_id"], row["name"], row["created_at"])
            for row in self.db_manager.list_players()
        ]

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def delete_player(self, player_id):
        return self.db_manager.remove_player(player_id)
