"""Player profiles and player management."""

import time

MAX_NAME_LENGTH = 20
DEFAULT_MAX_PROFILES = 20


class Player:
    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager
        self.last_error = ""

    def max_profiles(self):
        if self.config is not None:
            return self.config.get_max_player_profiles()
        return DEFAULT_MAX_PROFILES

    def list_players(self):
        return [
            Player(row["player_id"], row["name"], row["created_at"])
            for row in self.db.list_players()
        ]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def create_player(self, name):
        self.last_error = ""
        name = (name or "").strip()
        if not name:
            self.last_error = "玩家名称不能为空。"
            return None
        if len(name) > MAX_NAME_LENGTH:
            self.last_error = f"玩家名称不能超过 {MAX_NAME_LENGTH} 个字符。"
            return None
        players = self.list_players()
        if len(players) >= self.max_profiles():
            self.last_error = f"玩家档案数量已达上限（{self.max_profiles()}）。"
            return None
        if any(p.name == name for p in players):
            self.last_error = "该玩家名称已存在。"
            return None
        player_id = self._next_player_id(players)
        created_at = time.time()
        self.db.create_player(player_id, name, created_at)
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        self.last_error = ""
        if not self.db.delete_player(player_id):
            self.last_error = "未找到该玩家ID，删除失败。"
            return False
        return True

    @staticmethod
    def _next_player_id(players):
        highest = 0
        for player in players:
            digits = player.player_id[1:]
            if player.player_id[:1] == "P" and digits.isdigit():
                highest = max(highest, int(digits))
        return f"P{highest + 1:03d}"
