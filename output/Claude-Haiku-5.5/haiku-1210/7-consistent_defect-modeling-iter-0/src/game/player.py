"""Player profiles and player management."""
from __future__ import annotations

import time


class Player:
    """A player profile."""

    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles.

    Profiles are stored in the database. The configured profile limit
    (SystemConfig.maxPlayerProfiles, default 10) is a soft guideline shown to
    the user; creating a new player ID is never refused for capacity reasons.
    """

    MAX_NAME_LENGTH = 12

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns the Player, or None if the name is empty, too long or taken."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = self._next_player_id()
        created_at = time.time()
        self.db.create_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def _next_player_id(self):
        max_no = 0
        for row in self.db.list_players():
            pid = row["player_id"]
            if pid.startswith("P") and pid[1:].isdigit():
                max_no = max(max_no, int(pid[1:]))
        return f"P{max_no + 1:03d}"

    def list_players(self):
        return [
            Player(row["player_id"], row["name"], row["created_at"])
            for row in self.db.list_players()
        ]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
