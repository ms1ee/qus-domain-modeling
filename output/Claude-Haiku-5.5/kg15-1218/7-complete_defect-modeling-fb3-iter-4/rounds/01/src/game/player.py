"""Player model and player management."""

MAX_NAME_LENGTH = 20
MAX_PLAYERS = 100


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


def _to_player(row):
    if row is None:
        return None
    return Player(row["player_id"], row["name"])


class PlayerManager:
    """Creates, looks up and deletes player identities."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None for invalid, duplicate or over-limit requests."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH or name.isdigit():
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        if len(self.db.list_players()) >= MAX_PLAYERS:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        return _to_player(self.db.get_player(player_id))

    def get_player_by_name(self, name):
        return _to_player(self.db.get_player_by_name(name))

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        """Delete a player without battle records. Returns True on success."""
        return self.db.delete_player(player_id)
