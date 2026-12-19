"""Player profile model and management."""

MAX_NAME_LENGTH = 20
MAX_PROFILES = 10


class Player:
    """A registered player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player({self.player_id!r}, {self.name!r})"


class PlayerManager:
    """Creates, looks up and deletes player profiles (at most MAX_PROFILES stored)."""

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a new profile with a fresh player ID; returns None when rejected.

        Rejected when the name is empty/too long/duplicated, or when the
        system already stores MAX_PROFILES player profiles.
        """
        if name is None:
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= MAX_PROFILES:
            return None
        if self.db.get_player_by_name(name) is not None:
            return None
        player_id = self.db.create_player(name)
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def get_player_by_name(self, name):
        row = self.db.get_player_by_name(name)
        return Player(row["player_id"], row["name"]) if row else None

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def list_roster(self, limit=10):
        """Return the stored profiles (at most `limit`), oldest first."""
        players = self.list_players()
        return players[-limit:] if limit else players

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
