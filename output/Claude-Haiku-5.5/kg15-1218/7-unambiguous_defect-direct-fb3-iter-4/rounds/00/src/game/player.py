"""Player profiles and management."""

MAX_PLAYERS = 20
MAX_NAME_LENGTH = 12


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists, retrieves and deletes player profiles."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns a Player, or None if invalid/full/duplicate."""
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

    def delete_player(self, player_id):
        """Delete a player profile. Returns True on success."""
        return self.db.delete_player(player_id)

    def list_players(self):
        """Return all players as Player objects."""
        return [Player(p["player_id"], p["name"]) for p in self.db.list_players()]

    def get_player(self, player_id):
        """Return a Player for the id, or None."""
        record = self.db.get_player(player_id)
        if record is None:
            return None
        return Player(record["player_id"], record["name"])
