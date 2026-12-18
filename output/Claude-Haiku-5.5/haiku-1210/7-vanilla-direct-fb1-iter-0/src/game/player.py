"""Player profile management."""

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    """A registered player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, lists and deletes player profiles (max 10)."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid,
        duplicated, or the 10-player limit has been reached."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(p["player_id"], p["name"]) for p in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
