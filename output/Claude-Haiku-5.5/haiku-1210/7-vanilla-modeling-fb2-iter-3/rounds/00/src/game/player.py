"""Player profile management (up to 10 players)."""

import time

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = str(player_id)
        self.name = name
        self.level = level
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes player profiles through the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def list_players(self):
        return [
            Player(r["player_id"], r["name"], r["level"], r["created_at"])
            for r in self.db.list_players()
        ]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["level"], row["created_at"])

    def _next_player_id(self):
        existing = {r["player_id"] for r in self.db.list_players()}
        for i in range(1, 1000):
            candidate = f"P{i:03d}"
            if candidate not in existing:
                return candidate
        raise RuntimeError("no free player id available")

    def create_player(self, name):
        """Create a player. Returns Player, or None when invalid, duplicate or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        if self.db.player_name_exists(name):
            return None
        player_id = self._next_player_id()
        created_at = int(time.time())
        self.db.add_player(player_id, name, created_at, 1)
        return Player(player_id, name, 1, created_at)

    def delete_player(self, player_id):
        """Delete a player profile. Returns True if a player was removed."""
        return self.db.remove_player(player_id)
