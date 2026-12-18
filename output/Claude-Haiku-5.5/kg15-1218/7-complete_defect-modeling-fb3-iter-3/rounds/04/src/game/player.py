"""Player model and player management."""

import time
import uuid


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    # Names are display labels only; the generated player_id is the identity,
    # so several profiles may share a name. No length cap is applied.

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player profile. Returns the Player, or None when the name is empty.

        Database errors are no longer swallowed: they propagate to the caller.
        """
        if name is None:
            return None
        name = str(name).strip()
        if not name:
            return None
        player_id = uuid.uuid4().hex
        self.db.insert_player(player_id, name, time.time())
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def find_by_name(self, name):
        row = self.db.get_player_by_name(name)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def has_ongoing_battle(self, player_id):
        return any(
            game["player1_id"] == player_id or game["player2_id"] == player_id
            for game in self.db.list_ongoing_games()
        )

    def delete_player(self, player_id):
        """Delete a player unless they are taking part in an unfinished battle."""
        if self.has_ongoing_battle(player_id):
            return False
        return self.db.delete_player(player_id)
