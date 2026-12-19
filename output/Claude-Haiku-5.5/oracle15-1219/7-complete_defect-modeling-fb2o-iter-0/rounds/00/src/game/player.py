"""Player model and player management."""


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = str(player_id)
        self.name = str(name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, lists and deletes player identities through the database."""

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is empty, too long, or taken."""
        if name is None:
            return None
        cleaned = str(name).strip()
        if not cleaned or len(cleaned) > self.MAX_NAME_LENGTH:
            return None
        player_id = self.db.create_player(cleaned)
        if player_id is None:
            return None
        return Player(player_id, cleaned)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
