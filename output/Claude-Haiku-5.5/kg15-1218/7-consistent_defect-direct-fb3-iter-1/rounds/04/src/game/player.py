"""Player profiles management."""
import time

MAX_PROFILES = 10


class Player:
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
    """Manages player profiles.

    New player IDs can always be created (no limit on stored profiles). The roster
    shown to users holds at most MAX_PROFILES (10) profiles.
    """

    MAX_NAME_LENGTH = 20
    MAX_PROFILES = MAX_PROFILES

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player profile. Returns Player, or None only when the name is invalid."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        player_id = self.db_manager.insert_player(name, time.time())
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        """Return the roster: at most MAX_PROFILES profiles, ordered by player ID."""
        rows = self.db_manager.list_players()
        return [Player(r["player_id"], r["name"]) for r in rows[:self.MAX_PROFILES]]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
