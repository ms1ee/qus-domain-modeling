"""Player profiles and player management (up to 10 players)."""


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, queries and deletes player profiles through the database."""

    MAX_PLAYERS = 10
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player; returns Player, or None if invalid, duplicate or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.MAX_PLAYERS:
            return None
        player_id = self.db_manager.add_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
