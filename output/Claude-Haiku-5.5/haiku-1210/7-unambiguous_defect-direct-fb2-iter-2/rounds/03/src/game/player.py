"""Player profile model and management."""
import time


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and looks up player profiles through the database layer."""

    MAX_PLAYERS = 10
    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        if self.db.count_players() >= self.MAX_PLAYERS:
            return None
        player_id = self.db.insert_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        """Delete a player unless they take part in an unfinished battle."""
        for game in self.db.fetch_ongoing_games():
            if player_id in (game["player1_id"], game["player2_id"]):
                return False
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.fetch_players()]

    def get_player(self, player_id):
        row = self.db.fetch_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])
