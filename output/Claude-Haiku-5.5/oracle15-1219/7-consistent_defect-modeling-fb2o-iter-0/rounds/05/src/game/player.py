"""Player profiles and player management."""

MAX_PLAYER_PROFILES = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = str(player_id)
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Manages stored player profiles.

    At most MAX_PLAYER_PROFILES profiles are stored. When the store is full,
    create_player returns None and no new profile is stored. Player IDs are
    never reused.
    """

    def __init__(self, db_manager):
        self.db = db_manager
        self.max_profiles = MAX_PLAYER_PROFILES
        self.last_evicted = None

    def create_player(self, name):
        self.last_evicted = None
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_profiles:
            return None
        player_id = self.db.insert_player(name)
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.get_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
