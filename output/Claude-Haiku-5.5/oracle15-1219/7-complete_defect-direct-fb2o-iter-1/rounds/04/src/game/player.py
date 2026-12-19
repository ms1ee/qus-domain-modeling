"""Player model and player management."""

MAX_PLAYER_PROFILES = 10


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists, looks up and deletes players through the database."""

    MAX_NAME_LENGTH = 20
    MAX_PROFILES = MAX_PLAYER_PROFILES

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player profile. Returns None if the name is invalid, duplicated,
        or the maximum number of player profiles has been reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if len(self.db_manager.list_players()) >= self.MAX_PROFILES:
            return None
        player_id = self.db_manager.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]
