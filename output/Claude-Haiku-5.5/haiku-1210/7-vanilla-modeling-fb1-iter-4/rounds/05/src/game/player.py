"""Player model and player management (max 10 profiles)."""
import time


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player({self.player_id!r}, {self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    def __init__(self, db_manager, max_players=10):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Create a player profile whose player ID is the given name.

        Returns Player, or None if the name is empty, already used, or the
        maximum number of players has been reached.
        """
        name = (name or "").strip()
        if not name:
            return None
        if self.db.count_players() >= self.max_players:
            return None
        if self.db.get_player(name) is not None or self.db.get_player_by_name(name) is not None:
            return None
        self.db.create_player(name, name, time.time())
        return Player(name, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
