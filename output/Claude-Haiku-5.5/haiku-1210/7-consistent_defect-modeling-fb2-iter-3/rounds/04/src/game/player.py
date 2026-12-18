"""Player profiles."""

import re

NAME_PATTERN = re.compile(r"^[\w\u4e00-\u9fff-]{1,16}$")
MAX_PLAYER_PROFILES = 10


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __str__(self):
        return self.name


class PlayerManager:
    """Creates, looks up and deletes player profiles stored in the database.

    At most MAX_PLAYER_PROFILES profiles are stored; creating an additional
    profile while the store is full is rejected and returns None."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    @staticmethod
    def _from_record(record):
        return Player(record["player_id"], record["name"])

    def create_player(self, name):
        if not isinstance(name, str):
            return None
        name = name.strip()
        if not NAME_PATTERN.match(name):
            return None
        if self.db_manager.find_player_record_by_name(name) is not None:
            return None
        if len(self.db_manager.list_player_records()) >= MAX_PLAYER_PROFILES:
            return None
        player_id = self.db_manager.create_player_record(name)
        if player_id is None:
            return None
        return Player(player_id, name)

    def get_player(self, player_id):
        record = self.db_manager.get_player_record(getattr(player_id, "player_id", player_id))
        return self._from_record(record) if record else None

    def find_by_name(self, name):
        record = self.db_manager.find_player_record_by_name(name)
        return self._from_record(record) if record else None

    def list_players(self):
        return [self._from_record(r) for r in self.db_manager.list_player_records()]

    def delete_player(self, player_id):
        return self.db_manager.delete_player_record(getattr(player_id, "player_id", player_id))
