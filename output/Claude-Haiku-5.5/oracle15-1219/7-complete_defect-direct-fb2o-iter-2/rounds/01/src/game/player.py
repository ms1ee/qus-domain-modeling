"""Player model and player management."""

MAX_NAME_LENGTH = 20
# Maximum number of player profiles the system keeps. The PRD does not state
# a value, so a fixed system limit is used; deleting a player frees a slot.
MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes players through the database layer."""

    MAX_PLAYERS = MAX_PLAYER_PROFILES

    def __init__(self, db_manager):
        self.db = db_manager

    def create_player(self, name):
        """Create a player.

        Returns a Player, or None if the name is empty, too long, already used,
        or the maximum number of player profiles has already been reached.
        """
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        if len(self.db.list_players()) >= self.MAX_PLAYERS:
            return None
        player_id = self.db.create_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def list_players(self):
        return [Player(pid, name) for pid, name in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row[0], row[1]) if row else None
