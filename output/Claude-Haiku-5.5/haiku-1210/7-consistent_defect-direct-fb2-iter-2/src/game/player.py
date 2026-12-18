"""Player profiles and profile management."""


class Player:
    """A player profile."""

    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, lists and deletes player profiles stored in the database."""

    MAX_PROFILES = 10
    MAX_NAME_LENGTH = 16

    def __init__(self, db_manager):
        self.db = db_manager
        self.last_error = ""

    def list_players(self):
        return [Player(row["player_id"], row["name"]) for row in self.db.fetch_players()]

    def get_player(self, player_id):
        row = self.db.fetch_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def create_player(self, name):
        """Create a profile. Returns Player, or None (see last_error) when refused."""
        self.last_error = ""
        name = (name or "").strip()
        if not name:
            self.last_error = "玩家名称不能为空。"
            return None
        if len(name) > self.MAX_NAME_LENGTH:
            self.last_error = f"玩家名称不能超过 {self.MAX_NAME_LENGTH} 个字符。"
            return None
        if self.db.count_players() >= self.MAX_PROFILES:
            self.last_error = f"玩家档案已达上限（{self.MAX_PROFILES} 个），请先删除不需要的档案。"
            return None
        player_id = self.db.insert_player(name)
        if player_id is None:
            self.last_error = "该玩家名称已存在。"
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
