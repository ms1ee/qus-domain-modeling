"""Player profiles management (max 10 profiles)."""


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    MAX_PLAYERS = 10
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def count_players(self):
        return self.db.count_players()

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.count_players() >= self.MAX_PLAYERS:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row[0], row[1]) if row else None

    def list_players(self):
        return [Player(row[0], row[1]) for row in self.db.list_players()]
