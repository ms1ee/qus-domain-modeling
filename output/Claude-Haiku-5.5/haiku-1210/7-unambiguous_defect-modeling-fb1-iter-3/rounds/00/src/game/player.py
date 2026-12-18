"""Player model and player management."""
import re
import time

DEFAULT_MAX_PLAYERS = 20
MAX_NAME_LENGTH = 12
_ID_PATTERN = re.compile(r"P(\d+)")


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
        self.db_manager = db_manager
        self.max_players = DEFAULT_MAX_PLAYERS

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        clean = name.strip()
        if not clean or len(clean) > MAX_NAME_LENGTH:
            return None
        existing = self.list_players()
        if len(existing) >= self.max_players:
            return None
        if any(p.name.lower() == clean.lower() for p in existing):
            return None
        player_id = self._next_player_id(existing)
        self.db_manager.add_player(player_id, clean, int(time.time()))
        return Player(player_id, clean)

    @staticmethod
    def _next_player_id(existing):
        numbers = []
        for player in existing:
            match = _ID_PATTERN.fullmatch(player.player_id)
            if match:
                numbers.append(int(match.group(1)))
        return f"P{max(numbers, default=0) + 1:03d}"

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        if not isinstance(player_id, str):
            return False
        return self.db_manager.delete_player(player_id.strip().upper())
