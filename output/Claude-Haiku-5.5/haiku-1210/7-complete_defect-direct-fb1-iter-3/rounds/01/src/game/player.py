"""Player model and player management."""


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
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns a Player, or None if the name is invalid or taken."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        player_id = self.db_manager.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        data = self.db_manager.get_player(player_id)
        if data is None:
            return None
        return Player(data["player_id"], data["name"])

    def list_players(self):
        return [Player(d["player_id"], d["name"]) for d in self.db_manager.list_players()]
