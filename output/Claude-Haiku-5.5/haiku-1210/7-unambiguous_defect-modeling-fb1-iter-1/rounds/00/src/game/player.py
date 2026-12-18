"""Player profiles and player management."""

import time
import uuid  # noqa: F401  (kept for potential future id strategies)

MAX_NAME_LENGTH = 12
DEFAULT_MAX_PLAYER_PROFILES = 20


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
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, max_profiles=None):
        self.db = db_manager
        self.max_profiles = max_profiles or DEFAULT_MAX_PLAYER_PROFILES

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.fetch_players()]

    def get_player(self, player_id):
        row = self.db.fetch_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def is_full(self):
        return self.db.count_players() >= self.max_profiles

    def _next_player_id(self):
        numbers = []
        for row in self.db.fetch_players():
            pid = row["player_id"]
            if pid.startswith("P") and pid[1:].isdigit():
                numbers.append(int(pid[1:]))
        return f"P{(max(numbers) if numbers else 0) + 1:03d}"

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if invalid or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.is_full():
            return None
        player_id = self._next_player_id()
        self.db.insert_player(player_id, name, time.time())
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
