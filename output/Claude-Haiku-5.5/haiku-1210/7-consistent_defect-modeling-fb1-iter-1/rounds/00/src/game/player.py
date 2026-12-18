"""Player profiles and player ID management."""
import re
import time

MAX_NAME_LENGTH = 12
_PLAYER_ID_RE = re.compile(r"P(\d+)$")


class Player:
    """A player profile with a unique ID and display name."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return "Player(player_id=%r, name=%r)" % (self.player_id, self.name)


class PlayerManager:
    """Creates, lists and deletes player profiles through the database."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def create_player(self, name):
        """Create a new player profile. Returns Player, or None if the name is invalid/duplicate.

        New player IDs can always be created: there is no hard cap on profile count.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = self._next_player_id()
        if not self.db.create_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def profile_limit_reached(self):
        limit = getattr(self.config, "max_player_profiles", 10) if self.config else 10
        return self.db.count_players() >= limit

    def _next_player_id(self):
        highest = 0
        for row in self.db.list_players():
            match = _PLAYER_ID_RE.match(row["player_id"])
            if match:
                highest = max(highest, int(match.group(1)))
        return "P%03d" % (highest + 1)
