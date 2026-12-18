"""Player profiles and player management."""

import time

MAX_NAME_LENGTH = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = str(player_id)
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and lists player profiles (up to the configured limit)."""

    def __init__(self, db_manager, max_profiles=10):
        self.db = db_manager
        self.max_profiles = max_profiles

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(str(player_id))
        return Player(row["player_id"], row["name"]) if row else None

    def create_player(self, name):
        """Create a player profile. Returns Player, or None on failure
        (empty/too long name, duplicate name, or profile limit reached)."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        existing = self.db.list_players()
        if len(existing) >= self.max_profiles:
            return None
        if any(row["name"].lower() == name.lower() for row in existing):
            return None
        used_ids = {row["player_id"] for row in existing}
        player_id = None
        for number in range(1, 10000):
            candidate = f"P{number:03d}"
            if candidate not in used_ids:
                player_id = candidate
                break
        if player_id is None:
            return None
        if not self.db.add_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.remove_player(str(player_id))
