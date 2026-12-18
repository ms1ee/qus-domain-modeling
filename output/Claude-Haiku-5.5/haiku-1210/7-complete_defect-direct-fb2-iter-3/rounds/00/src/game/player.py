"""Player model and player management."""


class Player:
    """A registered player."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Create, look up, list and delete players."""

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def get_player_by_name(self, name):
        row = self.db.get_player_by_name((name or "").strip())
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
