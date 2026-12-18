"""Player profile management (up to 10 players)."""
import time

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 30


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return "Player(%r, %r)" % (self.player_id, self.name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player profile; returns None on invalid name or when the limit is reached."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db.insert_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(p["player_id"], p["name"]) for p in self.db.list_players()]

    def get_player(self, player_id):
        record = self.db.get_player(player_id)
        if record is None:
            return None
        return Player(record["player_id"], record["name"])

    def count(self):
        return self.db.count_players()
