"""Player profile management."""

MAX_PLAYERS = 20
MAX_NAME_LENGTH = 12


class Player:
    """A player profile."""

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
    """Creates, deletes and looks up players through the database layer."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player. Returns Player, or None if the name is invalid,
        duplicated, or the player limit has been reached."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > MAX_NAME_LENGTH or any(ch.isspace() for ch in name):
            return None
        if self.db_manager.count_players() >= MAX_PLAYERS:
            return None
        player_id = self.db_manager.insert_player(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player_row(player_id)
        return Player(row[0], row[1]) if row else None

    def list_players(self):
        return [Player(pid, name) for pid, name in self.db_manager.list_player_rows()]
