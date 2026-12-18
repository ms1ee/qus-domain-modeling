"""Player profiles and management."""
import time

MAX_PLAYERS = 100
MAX_NAME_LENGTH = 32


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player({self.player_id}, {self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def create_player(self, name):
        """Creates a player profile.

        Returns a Player, or None if the name is invalid or the player limit is reached.
        If a profile with the same name already exists, that existing profile is returned,
        so repeated creation with the same name does not break dependent operations.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        existing = next((p for p in self.list_players() if p.name == name), None)
        if existing is not None:
            return existing
        if self.db.count_players() >= self.max_players:
            return None
        player_id = self.db.add_player(name, int(time.time()))
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(pid, name) for pid, name in self.db.get_players()]

    def get_player(self, player_id):
        name = self.db.get_player_name(player_id)
        return Player(player_id, name) if name is not None else None
