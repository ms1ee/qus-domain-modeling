"""Player profile model and management."""

MAX_NAME_LENGTH = 16


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a new player profile. Returns None for empty/duplicate names."""
        cleaned = (name or "").strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        player_id = self.db.insert_player(cleaned)
        if player_id is None:
            return None
        return Player(player_id, cleaned)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
