"""Player profile management."""

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 12


class Player:
    """A player profile. player_id is the database identifier."""

    def __init__(self, player_id, name):
        self.player_id = int(player_id)
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles (max 10 players)."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns a Player, or None if invalid, duplicate or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db.add_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
