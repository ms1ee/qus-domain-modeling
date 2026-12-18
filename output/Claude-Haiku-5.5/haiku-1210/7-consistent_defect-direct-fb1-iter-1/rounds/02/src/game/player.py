"""Player profiles and player management."""

MAX_NAME_LENGTH = 20
MAX_PROFILES = 10


class Player:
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
    """Creates, lists and deletes player profiles through the database layer."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player profile.

        Returns Player, or None when the name is invalid, duplicated, or the
        system already stores MAX_PROFILES profiles.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= MAX_PROFILES:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
