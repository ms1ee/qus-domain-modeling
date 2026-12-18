"""Player model and player management."""

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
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
    def __init__(self, db_manager):
        self.db = db_manager
        self.last_error = ""

    def create_player(self, name):
        """Creates a player. Returns a Player, or None (see last_error) on failure."""
        self.last_error = ""
        if not isinstance(name, str) or not name.strip():
            self.last_error = "玩家名称不能为空。"
            return None
        name = name.strip()
        if len(name) > MAX_NAME_LENGTH:
            self.last_error = f"玩家名称不能超过 {MAX_NAME_LENGTH} 个字符。"
            return None
        if self.db.count_players() >= MAX_PLAYERS:
            self.last_error = f"最多只能保存 {MAX_PLAYERS} 名玩家。"
            return None
        player_id = self.db.insert_player(name)
        if player_id is None:
            self.last_error = "该玩家名称已存在。"
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db.get_player_row(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"])

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.get_players()]

    def count_players(self):
        return self.db.count_players()
