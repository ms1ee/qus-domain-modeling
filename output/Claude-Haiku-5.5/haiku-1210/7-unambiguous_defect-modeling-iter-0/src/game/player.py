"""Player model and player management."""

from datetime import datetime

from utils.config import DEFAULT_MAX_PLAYERS

MAX_NAME_LENGTH = 20
PLAYER_ID_PREFIX = "P"
DEFAULT_LEVEL = 1


class Player:
    """A registered player."""

    def __init__(self, player_id, name, level=DEFAULT_LEVEL):
        self.player_id = player_id
        self.name = name
        self.level = level

    def __repr__(self):
        return "Player(%r, %r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, deletes and queries player profiles stored in the database."""

    def __init__(self, db_manager, max_players=DEFAULT_MAX_PLAYERS):
        self.db_manager = db_manager
        self.max_players = max_players

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db_manager.count_players() >= self.max_players:
            return None
        player_id = self._next_player_id()
        created_at = datetime.now().isoformat(timespec="seconds")
        self.db_manager.insert_player(player_id, name, DEFAULT_LEVEL, created_at)
        return Player(player_id, name, DEFAULT_LEVEL)

    def _next_player_id(self):
        index = self.db_manager.count_players() + 1
        while True:
            candidate = "%s%03d" % (PLAYER_ID_PREFIX, index)
            if self.db_manager.get_player(candidate) is None:
                return candidate
            index += 1

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["level"])

    def list_players(self):
        return [
            Player(row["player_id"], row["name"], row["level"])
            for row in self.db_manager.list_players()
        ]
