"""Player model and player management."""

MAX_NAME_LENGTH = 12


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = int(player_id)
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes players through the database layer."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH or any(ch.isspace() for ch in name):
            return None
        player_id = self.db_manager.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        if self.db_manager.has_unfinished_games(player_id):
            return False
        return self.db_manager.delete_player(player_id)
