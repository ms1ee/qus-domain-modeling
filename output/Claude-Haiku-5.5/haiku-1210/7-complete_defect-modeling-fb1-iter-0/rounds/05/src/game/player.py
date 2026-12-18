"""Player model and player management."""

MAX_NAME_LENGTH = 32


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __str__(self):
        return str(self.name)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        if not isinstance(other, Player):
            return NotImplemented
        return self.player_id == other.player_id and self.name == other.name

    def __hash__(self):
        return hash((self.player_id, self.name))


class PlayerManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Returns the new Player, or None if the name is invalid or already used."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        player_id = self.db_manager.create_player(name)
        if player_id is None:
            return None
        return Player(int(player_id), name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def find_player_by_name(self, name):
        row = self.db_manager.get_player_by_name(name)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
