"""Player model and player management."""

import time
from collections import Counter

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 12
MAX_LEVEL = 10
LEVEL_STEP = 3


class Player:
    """A registered player."""

    def __init__(self, player_id, name, level=1, created_at=None):
        self.player_id = player_id
        self.name = name
        self.level = level
        self.created_at = created_at if created_at is not None else time.time()

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r}, level={self.level})"

    def __str__(self):
        return f"{self.name}({self.player_id})"


class PlayerManager:
    """Creates, deletes and queries player profiles."""

    max_players = MAX_PLAYERS

    def __init__(self, db_manager):
        self.db = db_manager
        self.last_error = ""

    def create_player(self, name):
        """Create a player. Returns Player, or None on failure (see last_error)."""
        name = (name or "").strip()
        if not name:
            self.last_error = "玩家名称不能为空。"
            return None
        if len(name) > MAX_NAME_LENGTH:
            self.last_error = f"玩家名称不能超过 {MAX_NAME_LENGTH} 个字符。"
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            self.last_error = f"玩家数量已达上限（{MAX_PLAYERS}）。"
            return None
        if self.db.player_name_exists(name):
            self.last_error = "该玩家名称已存在。"
            return None
        player_id = f"P{self.db.max_player_number() + 1:03d}"
        created_at = time.time()
        self.db.add_player(player_id, name, 1, created_at)
        self.last_error = ""
        return Player(player_id, name, 1, created_at)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return self._to_player(row) if row else None

    def find_player(self, key):
        """Find a player by ID or exact name."""
        for player in self.list_players():
            if player.player_id == key or player.name == key:
                return player
        return None

    def list_players(self):
        return [self._to_player(row) for row in self.db.get_players()]

    def refresh_levels(self):
        """Update each player's level from their number of wins."""
        wins = Counter(
            battle["winner_id"]
            for battle in self.db.get_finished_battles()
            if battle["winner_id"]
        )
        for row in self.db.get_players():
            level = min(MAX_LEVEL, 1 + wins.get(row["player_id"], 0) // LEVEL_STEP)
            if level != row["level"]:
                self.db.update_player_level(row["player_id"], level)

    @staticmethod
    def _to_player(row):
        return Player(row["player_id"], row["name"], row["level"], row["created_at"])
