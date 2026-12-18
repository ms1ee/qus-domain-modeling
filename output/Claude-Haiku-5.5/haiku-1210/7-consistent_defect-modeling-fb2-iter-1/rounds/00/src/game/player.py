"""Player profile model and management."""
import time
import uuid

MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Manages player profiles.

    At most MAX_PLAYER_PROFILES profiles are stored. Creating a new profile always
    succeeds (for a valid name): when the store is full, the oldest stored profile
    is replaced by the new one, so new player IDs can always be generated.
    """

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        profiles = self.db_manager.list_players()
        while len(profiles) >= MAX_PLAYER_PROFILES:
            self.db_manager.delete_player(profiles[0]["player_id"])
            profiles = profiles[1:]
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        self.db_manager.insert_player(player_id, cleaned, time.time())
        return Player(player_id, cleaned)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
