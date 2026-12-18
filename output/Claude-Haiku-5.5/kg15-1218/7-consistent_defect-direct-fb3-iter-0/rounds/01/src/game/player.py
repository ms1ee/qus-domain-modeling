"""Player profiles and management."""

MAX_NAME_LENGTH = 16
MAX_PLAYER_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists, retrieves and deletes player profiles through the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a new player profile. Returns None when the name is invalid
        or when the maximum number of stored profiles (10) has been reached."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self.db.create_player(cleaned)
        return Player(player_id, cleaned)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
