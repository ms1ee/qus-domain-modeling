"""Player profiles and player management."""

MAX_NAME_LENGTH = 12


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
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if not cleaned or len(cleaned) > MAX_NAME_LENGTH or any(ch.isspace() for ch in cleaned):
            return None
        player_id = self.db.add_player(cleaned)
        if player_id is None:
            return None  # duplicate name
        return Player(player_id, cleaned)

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
