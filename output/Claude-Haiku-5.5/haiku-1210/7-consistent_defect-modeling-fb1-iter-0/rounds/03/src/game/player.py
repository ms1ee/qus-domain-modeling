"""Player profiles and management."""

MAX_NAME_LENGTH = 20
MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and str(self.player_id) == str(other.player_id)

    def __hash__(self):
        return hash(str(self.player_id))

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if the name is invalid,
        already taken, or the system already stores the maximum of 10 profiles.
        New player IDs are always freshly generated.
        """
        if name is None:
            return None
        name = str(name).strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYER_PROFILES:
            return None
        pid = self.db.create_player(name)
        if pid is None:
            return None
        return Player(pid, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def find_player(self, key):
        """Find a player by ID or by name."""
        key = str(key).strip()
        if not key:
            return None
        if key.isdigit():
            found = self.get_player(key)
            if found is not None:
                return found
        row = self.db.get_player_by_name(key)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def count_players(self):
        return self.db.count_players()

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
