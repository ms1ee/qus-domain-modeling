"""Player profile model and management."""

MAX_NAME_LENGTH = 20
DEFAULT_MAX_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = str(player_id)
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and self.player_id == other.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, looks up and deletes player profiles stored in the database.

    At most `max_profiles` profiles are stored. Creating a new profile always
    yields a new player ID; when the store is full, the oldest stored profile
    is removed to make room.
    """

    def __init__(self, db_manager, max_profiles=DEFAULT_MAX_PROFILES):
        self.db_manager = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        """Create a new player ID. Returns Player, or None for invalid/duplicate names."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        existing = self.db_manager.list_players()
        if any(row["name"] == name for row in existing):
            return None
        # Enforce the profile limit: evict the oldest stored profiles first.
        while len(existing) >= self.max_profiles and existing:
            oldest = existing.pop(0)
            self.db_manager.delete_player(oldest["player_id"])
        new_id = self.db_manager.add_player(name)
        if new_id is None:
            return None
        return Player(new_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"])
                for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
