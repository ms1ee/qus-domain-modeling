"""Player profile management."""

import time
import uuid

from utils.config import MAX_PLAYER_PROFILES


class Player:
    """A player profile."""

    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and looks up player profiles (max 10)."""

    NAME_MAX_LENGTH = 20

    def __init__(self, db_manager, max_profiles=MAX_PLAYER_PROFILES):
        self.db = db_manager
        self.max_profiles = max_profiles
        self.last_error = ""

    def create_player(self, name):
        self.last_error = ""
        name = (name or "").strip()
        if not name:
            self.last_error = "玩家名称不能为空。"
            return None
        if len(name) > self.NAME_MAX_LENGTH:
            self.last_error = f"玩家名称不能超过 {self.NAME_MAX_LENGTH} 个字符。"
            return None
        if self.db.count_players() >= self.max_profiles:
            self.last_error = f"玩家数量已达上限（{self.max_profiles} 个）。"
            return None
        if self.db.name_exists(name):
            self.last_error = "该玩家名称已存在。"
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        now = time.time()
        if not self.db.add_player(player_id, name, now):
            self.last_error = "创建玩家失败，请重试。"
            return None
        return Player(player_id, name, now)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(r["player_id"], r["name"], r["created_at"]) for r in self.db.list_players()]
