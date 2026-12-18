"""Player model and player management."""

MAX_NAME_LENGTH = 12


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return f"{self.name}(#{self.player_id})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player; returns Player, or None if the name is invalid or taken."""
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
            return None
        player_id = self.db.create_player(cleaned)
        if player_id is None:
            return None
        return Player(player_id, cleaned)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
