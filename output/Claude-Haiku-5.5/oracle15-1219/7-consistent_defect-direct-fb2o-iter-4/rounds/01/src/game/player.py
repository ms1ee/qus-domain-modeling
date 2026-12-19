"""Player profiles and management."""

MAX_NAME_LENGTH = 12
MAX_PROFILES = 10


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = int(player_id)
        self.name = str(name)

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles.

    At most MAX_PROFILES profiles are stored at any time. Deleting a profile
    frees a slot, and new player IDs can always be assigned to new profiles.
    """

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= MAX_PROFILES:
            return None
        player_id = self.db.create_player(name)
        return Player(player_id, name)

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(int(player_id))
        return Player(row["player_id"], row["name"]) if row else None

    def delete_player(self, player_id):
        return self.db.delete_player(int(player_id))
