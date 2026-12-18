"""Player profile model and management."""


class Player:
    """A player profile identified by its database ID."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles through the database layer.

    New player IDs can always be created: no limit is imposed on the number of profiles.
    """

    MAX_NAME_LENGTH = 20

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def create_player(self, name):
        """Create a player; returns Player, or None when the name is empty or too long."""
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not name or len(name) > self.MAX_NAME_LENGTH:
            return None
        player_id = self.db_manager.create_player(name)
        return Player(player_id, name)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db_manager.list_players()]

    def delete_player(self, player_id):
        """Delete a player; refused when the player does not exist or has unfinished games."""
        if self.db_manager.get_player(player_id) is None:
            return False
        if self.db_manager.count_unfinished_for_player(player_id) > 0:
            return False
        self.db_manager.delete_player(player_id)
        return True
