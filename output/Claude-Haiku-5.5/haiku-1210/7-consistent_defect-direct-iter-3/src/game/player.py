"""Player profile model and management."""

MAX_PROFILES = 10
MAX_NAME_LENGTH = 12


class Player:
    """A player profile identified by player_id."""

    def __init__(self, player_id, name):
        self.player_id = int(player_id)
        self.name = str(name)

    def __repr__(self):
        return f"Player(player_id={self.player_id}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    MAX_PROFILES = MAX_PROFILES
    MAX_NAME_LENGTH = MAX_NAME_LENGTH

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player profile. Returns Player, or None if invalid, duplicate or full."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.MAX_PROFILES:
            return None
        player_id = self.db_manager.add_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(int(player_id))

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def count_players(self):
        return self.db_manager.count_players()
