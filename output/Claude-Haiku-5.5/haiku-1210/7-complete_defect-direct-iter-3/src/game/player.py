"""Player model and player management."""


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        if not isinstance(name, str) or not name.strip():
            return None
        clean = name.strip()
        player_id = self.db_manager.create_player(clean)
        if player_id is None:
            return None
        return Player(player_id, clean)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.get_players()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)
