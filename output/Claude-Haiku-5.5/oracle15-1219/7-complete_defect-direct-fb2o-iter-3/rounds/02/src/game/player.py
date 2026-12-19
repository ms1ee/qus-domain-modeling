"""Player model and player management."""

MAX_PLAYER_PROFILES = 100


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, queries and deletes players through the database layer.

    At most MAX_PLAYER_PROFILES player profiles may exist at the same time.
    """

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is empty, duplicated,
        or the maximum number of profiles has been reached."""
        if name is None:
            return None
        name = name.strip()
        if not name:
            return None
        if len(self.db_manager.list_players()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self.db_manager.insert_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def get_player_by_name(self, name):
        row = self.db_manager.get_player_by_name(name)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(row["player_id"], row["name"])
                for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
