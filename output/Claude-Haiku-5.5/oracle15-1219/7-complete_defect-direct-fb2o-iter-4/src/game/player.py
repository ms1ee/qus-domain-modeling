"""Player model and player management."""


class Player:
    """A registered player."""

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
    """Creates, lists and deletes players through the database."""

    MAX_NAME_LENGTH = 20
    # The PRD does not state the maximum number of player profiles; an explicit cap is enforced.
    MAX_PLAYERS = 10

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid, taken,
        or the maximum number of player profiles has been reached."""
        name = (name or "").strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if len(self.db.get_players()) >= self.MAX_PLAYERS:
            return None
        player_id = self.db.insert_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.get_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
