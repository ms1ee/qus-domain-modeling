"""Player model and management (max 10 profiles)."""

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = int(player_id)
        self.name = str(name)

    def __repr__(self):
        return "Player(%d, %r)" % (self.player_id, self.name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player profile. Returns Player, or None on failure."""
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db.insert_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        try:
            pid = int(player_id)
        except (TypeError, ValueError):
            return None
        row = self.db.get_player_row(pid)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        try:
            pid = int(player_id)
        except (TypeError, ValueError):
            return False
        return self.db.delete_player(pid)
