"""Player model and player management."""

MAX_PLAYERS = 50
MAX_NAME_LENGTH = 12


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db_manager = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Create a player. Returns Player, or None if name invalid/duplicate/limit reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.max_players:
            return None
        player_id = self.db_manager.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        record = self.db_manager.get_player(player_id)
        if record is None:
            return None
        return Player(record["player_id"], record["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
