"""Player model and player management."""

import time


class Player:
    """A registered player identified by player_id."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player({self.player_id!r}, {self.name!r})"

    def __str__(self):
        return self.name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    """Creates, deletes and queries players through the database layer."""

    MAX_NAME_LENGTH = 12
    MAX_PLAYERS = 10
    ID_PREFIX = "P"

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns the Player, or None when the name is invalid,
        taken, or the maximum number of player profiles has been reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH or any(ch.isspace() for ch in name):
            return None
        if len(self.db_manager.list_players()) >= self.MAX_PLAYERS:
            return None
        if self.db_manager.get_player_by_name(name) is not None:
            return None
        player_id = self._next_player_id()
        if not self.db_manager.add_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def _next_player_id(self):
        max_number = 0
        for row in self.db_manager.list_players():
            player_id = row["player_id"]
            if player_id.startswith(self.ID_PREFIX) and player_id[len(self.ID_PREFIX):].isdigit():
                max_number = max(max_number, int(player_id[len(self.ID_PREFIX):]))
        return f"{self.ID_PREFIX}{max_number + 1:03d}"

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]
