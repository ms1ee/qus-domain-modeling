"""Player profiles and player management."""

MAX_NAME_LENGTH = 12
DEFAULT_MAX_PLAYERS = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)


class PlayerManager:
    """Create, delete and query player profiles through the database."""

    def __init__(self, db_manager, max_players=DEFAULT_MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Create a player. Returns Player, or None if invalid/duplicate/full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.max_players:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]
