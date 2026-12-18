"""Player profile model and profile management."""

DEFAULT_MAX_PROFILES = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles backed by the database.

    Up to `max_profiles` profiles are kept: when the store is full, the oldest
    profile without any battle record is released to make room. New player IDs
    can always be created, so the store never blocks a new player.
    """

    def __init__(self, db_manager, max_profiles=DEFAULT_MAX_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if self.db.find_player_by_name(name) is not None:
            return None
        if self.db.count_players() >= self.max_profiles:
            victim = self.db.oldest_unused_player()
            if victim is not None:
                self.db.delete_player(victim)
        player_id = self.db.add_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
