"""Player profile model and player management."""

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, lists and deletes player profiles (max 10 players)."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns a Player, or None if the request is invalid."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db_manager.insert_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        """Delete a player profile. Returns True on success."""
        return self.db_manager.delete_player(player_id)

    def list_players(self):
        """Return all players as Player objects."""
        return [Player(row["player_id"], row["name"])
                for row in self.db_manager.get_players()]

    def get_player(self, player_id):
        """Return a Player by id, or None."""
        row = self.db_manager.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
